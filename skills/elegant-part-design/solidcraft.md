# SolidCraft Reference for Elegant Mechanical Parts

Apply these SolidCraft-specific patterns alongside `SKILL.md`.

## 1. Master Profiles

- Draw the master silhouette on the orthographic plane that carries the part's character (a side profile for links, a half-section for revolved housings, a plan outline for covers). Plane mapping: `XY` (x→+X, y→+Y, normal +Z), `XZ` (x→+X, y→**−Z**, normal +Y), `YZ` (x→+Y, y→+Z, normal +X).
- Build the silhouette from the curves the form needs, joined tangent with `sketch.constraint.tangent`: `sketch.line` and `sketch.arc.center_point` / `sketch.arc.three_point` for flat-faced parts; sparse `sketch.spline.fit_point` (4–8 points) or `sketch.conic` for flowing outlines and profiles. Verify `sketch.solve` reports `dof: 0` and 1 closed profile before extruding.
- Draw clearance envelopes (from the assembly or the requirements) as construction geometry or a separate check sketch, not as the master profile.
- Extrude the full outer envelope in one `solid.extrude` (`operation: "new"`, explicit `body_name`).
- To taper part thickness from a thicker hub to a leaner end without losing planar faces, create a slanted construction plane (`construct.plane`) and extrude with `to: {"plane": "OutboardPlane"}`. The resulting outboard face stays strictly planar, keeping perimeter fillets, `solid.shell`, and perpendicular counterbores reliable.
- Avoid stacks of 10 or more mesh-fitted spline sections joined to separate revolved hubs. They give G0 creases at each junction, block `solid.shell`, and make heavy files. For a sculpted form, use section 4: a guided loft or boundary surface with sparse curves.

- **Revolved housings:** revolve one half-section that already holds flanges, steps and their rounds; then add ears or mounts by extruding from a flat land and blend them in.
- **Covers:** extrude the plan outline, `solid.boolean` intersect with one large crown body (a revolved or extruded large-radius arc), then the perimeter round and `solid.shell` from the open face.

## 2. Generous, Parametrically Robust Fillets

- **Fillet before hollowing and before detail cuts.** Apply the primary perimeter round (`R1`) immediately after `solid.extrude` while the outer loop is unbroken.
- **Use one pick per tangent chain.** One pick on an edge takes its whole tangent chain, so one point on a G1-continuous outer loop rounds the entire perimeter. Do not list 8–20 individual edge picks.
- **Pick by face when rounding an entire planar face boundary.** `solid.fillet` takes `faces`: a point on the face, or its name as `model.faces` lists it. It rounds every edge of that face.
- **G2 is limited.** `solid.fillet` `type` takes `constant` (the default), `chord`, `variable`, `two_distance`, `spline` and `curvature` (alias `g2`). `curvature` works only between planar faces along straight edges, so a perimeter with arcs takes `constant`. Leave the too-large-radius mode on `exact` (the default), so a radius that does not fit is refused with the largest that fits. Do not let it shrink silently.
- **Preserve parametric survival.** SolidCraft resolves an edge pick once at build time and tracks that topological edge when parameters change on the saved `.sc` design (`sc run --in build/part.sc --param key=val`). Always test parameter edits against the saved `.sc` file—never replay the raw `.json` script with `--param`, which invalidates hardcoded pick coordinates.

## 3. Hollowing and Internal Structure

- **`solid.shell` needs analytic faces.** On a flat-faced part, when the master profile uses lines and tangent arcs (producing planes and cylinders) and `R1` meets only plane-to-plane or plane-to-cylinder edges, call `solid.shell`, removing the planar mating face (`faces`: a point on that face, or its `model.faces` name; `thickness: "wall"`, `direction: "inside"`). The inner wall follows `R1` automatically.
- **Know the `solid.shell` boundary.** SolidCraft refuses `solid.shell` with `offset: only bodies with planes, cylinders, cones, spheres and tori` on bodies containing lofted, swept, or curved-to-curved fillet faces. When a body has those faces, do not write a second multi-section cavity loft. Instead, apply `sketch.offset` (`-wall`) to the master sketch, extrude `operation: "cut"` from the mating face to `wall` short of the outer face, and fillet the pocket floor (`R >= 3.2 mm`).
- **Build internal bosses after hollowing.** Extrude mounting columns and dowel bosses (`operation: "join"`) from the mating plane to the inner ceiling (`to: {"plane": "OutboardPlane"}`, `to_offset: "-wall/2"`). Keep bosses off grazing tangency with curved walls to avoid `Boolean retry` warnings.
- **Use sketch extrude cuts near curved faces.** Primitive `solid.box` or `solid.cylinder` cuts that graze curved faces can fail with `the exact fallback ... takes planar faces only`. Replace them with a closed sketch profile and `solid.extrude` (`operation: "cut"`).
- **Cut architectural reveals cleanly.** To visually separate a cap or zone without protruding a separate cylinder, sketch a circle inside the flat outboard land (clear of `R1`) and cut with `solid.extrude` using `thin: true`, `thickness: "0.8 mm"`, `distance: "0.7 mm"`, `operation: "cut"`.

## 4. Sculpted and Crowned Forms

- Drive `solid.loft` with **explicit `rails`** (`1..16` guide rails drawn on the master orthogonal silhouette sketches) and **2–4 clean sections** rather than 15+ unguided XY slices.
- Embed the shoulder round in the loft sections (rounded-rectangle profiles of lines + tangent arcs) so the lofted solid already carries a consistent `R1` highlight without needing a fragile curved-to-curved fillet.
- Use `leave: [{"angle": ..., "strength": ...}, ...]` when lofting without rails to control end tangency smoothly.
- For subtle single-direction crowning, intersect with a large-radius cylinder (`R >= 350 mm`) before cutting planar spot-faces for every screw counterbore; remember that curved-to-curved intersection fillets will require offset-pocket hollowing instead of `solid.shell`.
- For smooth multi-sided surface patches (such as a body shroud nose), use `surface.boundary` or `surface.patch` with `continuity: "g2"`, then close with `surface.stitch` and `surface.thicken`.

## 5. Fasteners, Print Faces, and Verification Commands

- **Fasteners:** Use `solid.hole` with `clearance: "M3"` or `"M4"` and `head: "ISO 4762"` on planar faces (with `references` to straight edges or circular centres so holes track parameter edits). Never cut a counterbore into a curved dome or fillet flank.
- **Print orientation:** Mark the planar parting face with `body.print_face` and verify `body.print_faces` reports `all_set: true`. Export STL/3MF via `file.export` with `lay_on_print_faces: true`.
- **Stage checks:** when a feature may have silently missed (a cut, a fillet), run `bin/sc eval build/<part>.sc --quiet --json-out /dev/stdout` once and compare the volume and face count. Do not run it after every step.
- **Hole audit:** run `bin/sc exec --in build/<part>.sc inspect.holes "{}"` only when fasteners changed.
- **Renders:** in the loop, make one `bin/sc snapshot --in build/<part>.sc --out scratch/<part>/v.png --view <reference view> --no-grid --quality coarse`. At the gate, make the reference views and the assembled poses. Use `--section` only for a specific doubt.
- **Keep files light without limiting the form:** heavy files (20–35 MB `.sc`) came from mesh-fitted spline tables (about 24 points per section across 17 sections), not from curvature itself. Use sparse, fair splines (4–8 points), lofts with 2–4 sections and rails, or boundary surfaces for sculpted forms. Do not keep `.bak` copies of `.sc` files; the JSON script is the source.
- **Parametric edit check (gate only):** Run `bin/sc run --in build/<part>.sc --param <key>=<new_val> --quiet` and confirm zero errors and expected mass/bbox shift.
