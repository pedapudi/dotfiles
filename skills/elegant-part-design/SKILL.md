---
name: elegant-part-design
description: Use before designing, sculpting or revising any visible mechanical part in parametric CAD (links and limbs, motor and bearing housings, covers and enclosures, brackets and plates, heads, feet, handles), and before briefing another agent to do so. It sets the form method, radius family, joint and fastener rules, manufacturing limits and the review gate. CAD recipes are in solidcraft.md and fusion.md beside this file.
---

# Elegant part design

A visible part must read as one designed object. It should have restrained continuous surfaces, crisp consistent radii, fasteners on clean flat lands, legible labels and colour used for function. Call this a precision-instrument aesthetic. Never attribute it to a design brand.

**The failure this skill prevents:** a part assembled from primitives. For example, a disc, a tube and a boss joined with no blends, or a box with cylinders stuck on. Its outline can match a reference to a fraction of a millimetre and still look wrong. Outline numbers alone never prove form.

Read `solidcraft.md` or `fusion.md` for the commands.

## 1. Before geometry

1. **Collect the references:** the target images (renders, studio images, profile sketches) and the previous model. Look at them.
2. **Find out how the reference was built.** Read its feature tree or source if it exists. Use it to understand the form. Choose the simplest construction that preserves the intended surfaces and interfaces.
3. **Write a five-line form brief** in your notes before the first sketch:
   - **Primary gesture:** the one unbroken silhouette that ties every zone together, for example end round → waist → end round on a link, or plan outline plus crown on a cover.
   - **Datums:** the flat parting or print face, and which outer faces stay flat for screws and labels.
   - **Section language:** for example a flat face with a shoulder round, a gentle crown, or a fully sculpted doubly curved skin. Take it from the reference and keep it consistent.
   - **Radius family:** R1, R2 and R3 values, stored as parameters (section 4).
   - **Joints, splits and colour:** where the split line goes; which diameters match across each joint and the reveal gap there; which colour means what.

## 2. Build from master profile sketches

**Derive geometry from function. Never fit it to a reference mesh or outline.**
- **Requirements bound the form; they are not the form.** Clearance envelopes, keep-outs, board outlines and swept volumes say where the part must not go. They are inner limits and checks. The master curves are drawn around them as the form the brief describes. A plan polygon of clearance lines with rounded corners, extruded straight, gives a blocky part however well its numbers are derived.
- Every element of the master layout comes from a requirement:
  - the rounds come from what they house (a motor envelope or bearing seat plus gap plus wall);
  - centres come from the kinematics (joint axes, link lengths);
  - concave edges are the largest curve that clears the moving parts' swept envelope;
  - minimum widths and thicknesses come from the load case;
  - the few remaining free values (a front-edge radius, a crown, a bow) are named design parameters chosen for the look.
- The reference image or old model is a check afterwards. Explain each visible difference by a parameter; do not minimise it with curve fitting, optimisers or point tables.
- Keep a parameter table: each value and the requirement that set it.
- **Know why each feature is there.** Appearance is a legitimate reason, alongside structure, clearance, mass, assembly, routing and grip. Before carrying a feature over from a reference, understand what it did there and weigh its cost in this part's process. For example, a lightening channel saves mass in machined stock but only thins a printed shell, so on a printed part it has to earn its place on looks alone.

- One closed master silhouette sketch per part, in the view that carries the most character (section 2a). It includes the end rounds, flanges and bosses that show from outside, so no separate disc or boss is joined on later.
- Add a second sketch or a datum plane for thickness: parting plane, wall, and an outboard taper or crown. Add a third view only when the part curves in two directions.
- Make every curve joint tangent (G1) or better.
- **Choose geometry that expresses the intended form.**
  - Use whatever curves and surfaces the form needs: arcs, splines, crowned, lofted or doubly curved, or boundary surfaces.
  - Draw each curve with the fewest control points that hold its shape: a fair spline of 4–8 points, not a table of dozens of points fitted to a mesh.
  - Sparse control gives smoother highlights and lighter, faster files. Do not get speed by flattening a form the design calls for.
  - Lines and arcs suit flat-faced parts and keep shells and screw lands simple. Choose them when the reference is flat-faced, not by default.
- Allow room for the perimeter round at concave edges. Start near 1.5 × R1 and check the actual blend.
- **Neighbouring parts share construction geometry.** A joint circle, a hub radius or a reveal gap is a shared parameter, so both mating ends follow one value.

## 2a. Primary-form strategy by part type

Pick the strategy that matches the part; the rest of this skill applies to all of them.

| Part type | Master views | Primary solid |
|---|---|---|
| Link, arm, limb, lever (long, mostly flat-sided) | Side profile; thickness or taper plane | Extrude the profile to a flat or slanted plane, or loft 2–4 sections on rails taken from the profile; then one perimeter round |
| Housing or drum around a rotating part (motor, bearing, wheel hub) | Half-section profile about the axis; plan view for ears and mounts | Revolve one profile that already holds the flange, steps and fillets; grow ears and mounts from it as blended features with flat screw lands |
| Cover, shell, enclosure, head | Plan outline plus side or end crown | Extrude the plan outline and trim it with one crown surface (or a boundary surface); one perimeter round; shell from the open face; windows and bezels as secondary features. Sides that lean, taper or wrap a part need a loft on rails from the plan and side masters, not a vertical extrude |
| Bracket, plate, frame member (sheet or machined) | Flat outline | Tangent-arc outline with one corner radius; lightening pockets as offsets of the outline; edge breaks on visible edges |
| Contact or end part (foot, bumper, handle, knob) | Profile at the contact pose; the section it continues | Shape for the contact (section 6); its entry matches the neighbour's section |
| A chain of parts (a limb, a body and head) | One master layout for the whole chain | Each part's profile is drawn from the shared layout, so joint circles, widths and reveals agree |

## 3. Build order: primary, then secondary, then tertiary

1. Parameters and datum planes.
2. Master sketches, fully constrained.
3. **One primary solid** from the master sketch: an extrude to a plane, or a guided loft with 2–4 sections and rails. Never join separate revolved pucks, spheres or pipe bosses onto the visible exterior. Use primitives only as cutting tools and for hidden internals.
4. **One R1 perimeter round** on the unbroken outer loop: one tangent-chain pick, before any cut or shell.
5. Hollow from the flat parting face: a shell, or an offset pocket.
6. Internal structure from the parting face: bosses, ribs, dowels, bearing seats, and pockets for metal plates.
7. Secondary features: openings, fork clearances, and shallow reveal grooves 0.6–0.8 mm wide and deep.
8. Bores and counterbores, last, on flat lands only.
9. R3 edge breaks on opening rims and counterbore lips.

Caps (over a hub, axle or bearing) are a shallow dome or a reveal on the primary body, blended in. They sit flush with the perimeter or at most 1.5 mm proud, and are never a separate cylinder with a hard seam. A bolt recess fits the head and tool snugly. An oversized recess reads as a pipe end.

## 4. Radius family

Start with three related exterior radii. The proportions below guide appearance. Loads, fits, assembly and tooling set functional dimensions.

| Tier | Use | Size |
|---|---|---|
| R1 | Primary shoulder, continuous around the whole perimeter | 0.15–0.25 × local depth (about 4–6 mm on limbs, 8–16 mm on covers) |
| R2 | Feature blends and internal milled corners | 0.4–0.5 × R1, for example 3.2 mm with a 6 mm cutter |
| R3 | Edge breaks on openings, reveals and counterbore lips | 0.6–1.0 mm |

- The sizes are starting proportions for the look. The real limits are the cutter radius and what the part must clear or house.
- No arbitrary intermediate radii on neighbouring edges.
- A radius stays constant along a chain unless the brief says otherwise.
- Do not drop the perimeter round to make a build pass. Fix the profile instead.

## 5. Section shape and continuity

- Use the section language from the form brief, all the way along the part. Do not mix a pillowed oval in one zone with a flat face in the next.
- **G0** is allowed only at deliberate steps, reveals and pocket rims, never inside one skin.
- **G1** is the minimum everywhere else.
- **G2** is for broad visible rounds where the kernel supports it.
- Width, thickness and section area change smoothly along the part, with no spikes at a hub, neck or joint. Size narrow sections for their load path and process.

## 6. Joints, hidden structure, split lines and fasteners

- **Joints:**
  - Mating ends match in width and edge radius.
  - Aim for an even reveal. Check running clearance through full travel with tolerances and deflection.
  - The next part in a chain picks up the section where the previous one ends: a link continues into the next link, a cover meets its base at a matched round or a reveal, an end part continues the taper it terminates.
- **Hidden structure:**
  - Metal plates, spines, bearings and sleeves sit inside pockets opened from the parting face.
  - Size the remaining shell for its function and manufacturing process.
  - No metal edge or slab shows on the outside unless the brief makes it a feature.
- **Split lines:** on a flat mating boundary or inside a reveal, never across the middle of a crown.
- **Fasteners:**
  - Every exterior counterbore enters a flat face square to the screw axis, with enough flat land for seating and tool access. No crescent scallops on curved faces.
  - Screws sit on a shared bolt circle or at a constant offset from the silhouette.
  - Put screws inboard when assembly access allows.
  - Use the project's default screw (for example ISO 4762 M3/M4).
- **Contact surfaces (feet, bumpers, pads, handles):**
  - Shape them for the real contact: flat to the mating surface at the nominal pose, with a large rolling radius.
  - Keep contact on the intended face, not a rim, across the working range of angles from the motion data.

## 7. Manufacturing

- **No undercuts.**
  - Every face can be reached by a straight end mill, drill or tap from a listed setup direction.
  - Internal features open toward the parting face.
  - A ball end mill along a setup direction may finish a crowned face.
- **Internal milled corners:** allow for cutter radius, reach and runout.
- **Print:**
  - The parting face is flat and is the print face.
  - Layers run along the main bending load.
  - State the orientation of each part.
- Clamp loads go through metal sleeves or broad lands, not plastic threads.
- **Hardware:** check the hardware the owner already holds before changing a bought part. Flag every new purchase.

## 8. Fast loop and one review gate

Speed comes from a short loop and one gate. The aim is to see each change quickly, and to spend checks only where something could have changed. Add a check when a specific doubt calls for it, and say what the doubt is. Do not add checks by habit.

**Set up once:**
- Use one master layout for a part family (for example, a whole limb chain), so every part in the family is generated from it.
- One agent owns the whole family's form. Do not split neighbouring parts between agents.
- Rebuild changed parts and include the neighbours needed to check the affected interfaces.

**Each loop** (minutes, not hours):
1. Edit parameters or the master profile.
2. Build the changed part.
3. Make one render from the reference's camera, beside the reference.
4. Look at it, and decide the next edit.

Test the assumption most likely to change the shape early. Check assembly and removal with tools, leads and neighbouring parts present. Count what the builder must fit or remove when combining parts.

**Re-run a check only when its input changed:**

| Check | Re-run when this changed |
|---|---|
| Stress | A wall, plate, spine, bearing seat or load path changed |
| Clearance | An interface or the outer envelope moved |
| Holes | A fastener changed |

Otherwise cite the earlier result and its file.

**Review gate** (once per candidate, before the owner sees it):
1. The views the reference has (usually side and three-quarter), beside the reference, plus the part with its neighbours at the nominal pose and at both ends of travel, or with doors open for housings.
2. One silhouette overlay over the whole boundary, with no excluded bands.
3. The quick static interference check, and one primary-parameter edit that rebuilds cleanly.
4. The feature types in the part script match the section language in the form brief. A crowned or sculpted brief built only from straight lines, corner fillets and straight extrudes has not been built yet, whatever its renders' numbers say.
5. Stress results, only for items listed in the re-run table above.

Report briefly: the radii (R1, R2, R3), mass, minimum wall, what changed since the last gate, and the images.

The images decide the form. Add a section stack or a width plot only when the images leave a specific doubt, and say what the doubt was.

## 9. Briefing another agent

Brief with the purpose of the method as well as its rules. An agent follows every line literally, so say why each one matters, and which values are starting proportions rather than limits. These lines state the method:
- "Build the exterior as one primary solid from one tangent master profile. Do not join separate discs, bosses, spheres or boxes onto the exterior."
- "The clearance envelopes are limits the form must stay outside of; draw the master curves as the form itself, with the curve types and surfaces the section language needs."
- "Apply one continuous R1 perimeter round before shelling and cuts. If it fails, fix the profile; do not ship a sharp-edged or unrounded form."
- "Silhouette match covers the whole boundary, including hubs, necks, joints and corners. No excluded bands."
- "Counterbores only on flat lands, square to the screw, with adequate seating and tool clearance."
- "Render the part with its neighbours (at both ends of travel if it moves) before reporting."
- "Iterate in the fast loop (build the changed part, one render beside the reference); run the review gate once; re-run a check only when its input changed."
- Give the reference image paths and the form brief.
- Do not give numeric targets alone.
