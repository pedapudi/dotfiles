# Check catalogue

Each check names its outside source, the verdicts that block, and what it cannot see. Usage and options are in each script's docstring (`python3 <script> -h`).

## export_jlc.py: order files

Writes `staging/<board>-bom.csv`, `-cpl.csv` in JLC's columns, Gerbers and drills with `--gerbers`, and `staging/export.json` recording the board and staged file hashes for `gate.py`. CPL coordinates use the Gerber frame: Mid X = x, Mid Y = -y (KiCad's Y points down). Each placement takes the offsets row for its part: `rot = (kicad_rot + offset) mod 360`, and the centre moves by (dx, dy) turned with the part. Bottom-side parts use `180 - rot + offset`. This is a self-comparison: the output is checked by `check_orientation.py`.

## check_orientation.py: placement by the assembler

- **Source:** JLC's own EasyEDA footprint and symbol for the LCSC number, placed where the CPL row says. JLC places parts by that model.
- **Proves:** every JLC pad lands on our copper of the same pin (comparing full canonical pin tokens, not single letters, so `VIN`/`VOUT` or `SDA`/`SCL` swaps cannot pass); the orientation is shown by pin labels, the body outline, or the + mark when the pads alone would fit turned; only truly unpolarised 2-pin passives or explicitly identically-named symmetric pads pass as `irrelevant`; the CPL frame; CPL, BOM and board agree (duplicate BOM lines block).
- **Blocks:** PADS WRONG, BODY TURNED, MARK WRONG, NOT SHOWN, NO VENDOR DATA, FRAME, BOM DIFFERS, NOT ON BOARD, duplicate BOM/CPL rows.
- **Blind:** a wrong F.Fab outline (our statement of the body); bottom-side parts; changes on JLC's line. Use JLC's placement confirmation on every order.

## check_footprints.py: pads against the land pattern

- **Source:** land patterns transcribed from datasheets; else the JLC model where the orientation check showed it on that exact board file (hashed in `inputs`; weaker: pad centres only). Checks all multi-pad fitted parts plus any single-pad part with a reference row (such as SMD pogo pins).
- **Proves:** our pad covers at least 75 % of the maker's land on each axis, holes within 0.05 mm, drills clear the pin.
- **Blocks:** FAIL, UNCHECKED (custom footprint with no reference). `--allow-stock` passes KiCad library footprints as `accepted`, on the judgement that the library follows IPC-7351 for standard packages.
- **Blind:** errors in the transcription; paste and solder-mask apertures.

## check_pins.py: pins and net voltage ranges against the datasheet

- **Source:** pin tables transcribed from datasheets; JLC's symbol labels as a second reading; `nets.csv` normal and fault voltage ranges.
- **Proves:** pad set, pin names, every copper net has both a normal and a fault voltage range (missing ranges report `UNPROVEN` and block; use explicit `same` where fault and normal bounds coincide), normal range within recommended range and fault range within absolute maximum, required connections, no floating inputs, one push-pull driver per net, exposed pads connected.
- **Blocks:** FAIL, NOFILE, UNPROVEN. Many rows are REVIEW: a person reads relative limits, free-text requirements, name differences.
- **Blind:** a table transcribed wrong in the same way as the schematic (the JLC label column is the cross-check); behaviour and values.

## check_connectors.py: polarity and mating pairs (all boards together)

- **Source:** the maker's moulded marks (`connector-marks.csv`) and the other end of each cable (`mates.csv`).
- **Proves:** + carries a supply and - carries ground by the physical part; no contact position of one connector type carries ground on one board and supply on another; mating contacts agree in role and voltage across boards (missing marks on either side, unknown board names, or missing voltage ranges on a power mate block).
- **Blind:** a marks row transcribed wrong; the cable itself; signal swaps between non-power pins unless the mate lists them. Pairing by pad number alone passes a cable whose two ends are both wired against the marks.

## check_bom.py: identity, supply (per board and cross-board), cost

- **Source:** JLCPCB's public catalogue record per LCSC number, read live and cached per day. Includes padless assembled footprints (such as socket rows) to match `export_jlc.py`.
- **Proves:** the catalogue model is the named MPN (missing MPN fails; suffix differences are REVIEW); live stock covers the planned sets (counting `boards_per_set`, JLC's minimum assembly count and attrition) and reports stock divided by that need; `--all` sums shared parts across all boards (`_system/supply`); Basic / Preferred / Extended class; cost for 1, 2 and 5 sets with per-set and per-board totals.
- **Blocks:** catalogue mismatch, missing MPN, `INSUFFICIENT STOCK` (stock below planned need including attrition. An explicit `shortfall:` or `consign:` plan is required to waive it in `accepted.csv`). `THIN STOCK` is a review below 3 times need. That multiplier is a working guess for other buyers drawing from the reel before the order is placed.
- **Blind:** whether the part is right for the circuit; retail stock for hand-fit parts; price and stock after the read.

## check_drc.py: KiCad DRC and the fab's limits

- **Source:** KiCad DRC with schematic parity (the board against its own rules: a self-comparison), and the fab's minimum track, via drill, via annular ring, PTH drill and PTH annular ring (handling oval slots). Hashes local schematic sheets, project rules and libraries. KiCad checks actual pad geometry. The separate fab screen checks nominal plated-hole and slot dimensions.
- **Blocks:** DRC errors, unconnected items, parity issues, missing schematic (unless `--no-schematic`), DRC exclusions in the project, features under the fab limit; warnings with `--strict`.
- Runs on a copy of the board folder so the source is never touched.

## check_current.py: copper for continuous current

- **Source:** IPC-2221 at the rise from the board's ambient to a copper working limit below the laminate's glass transition; copper thickness from the board's stack-up.
- **Blocks:** missing `nets.csv` or zero screened nets; ambient >= copper limit; a narrow run at least five times its minimum width. Runs follow shared KiCad endpoints on one layer of one net and stop at branches; fewer vias on a net than the current needs; pours (`UNSCREENED`) until a field solve or hand calculation is recorded in `accepted.csv`.
- **Blind:** pulse and fault energy, branch current sharing, current crowding, heat from parts.

## check_thermal.py: sustained dissipation basis and temperature ratings

- **Source:** per-board `thermal.csv` citing maker datasheets/drawings for each power-dissipating and temperature-sensitive part.
- **Proves:** every candidate power/active part has a numeric sustained dissipation (`p_sustained_w`) with a cited `workload_basis` (reports a raw supply budget as `UNPROVEN`), every listed part has a numeric `t_max_c` with a real drawing citation (rejects blank or `assumed` sources as `UNPROVEN`), modeled temperatures fit ratings, and total board heat fits any configured architecture cap (`thermal.max_board_w`). Run `--init <file>` to scaffold a starter table.
- **Blocks:** missing `thermal_csv`, uncovered power/active parts, missing/assumed temperature sources, modeled temperature over rating, board heat over architecture ceiling.
- **Blind:** accuracy of the external thermal FEA/CFD model itself; transient pulse heating.

## coverage.py, review_context.py, gate.py

- `coverage.py` lists, per part (including padless assembled footprints), the worst verdict each check gave it, and prints the fault-class table with what each class still needs from a person.
- `review_context.py` writes the context for the independent review (flagging any net missing normal or fault voltage ranges); brief it with `review-brief-template.md`.
- `gate.py` copies `staging/` to `release-<date>/` with a manifest only when every required per-board and system check passed on those exact files, `staging/export.json` proves Gerbers/BOM/CPL match the current board, system checks covered the boards being released, BOM stock is fresh, and valid sign-offs exist. It never overwrites an earlier release.
