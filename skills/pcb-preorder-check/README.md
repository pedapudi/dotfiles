# pcb-preorder-check

Scripted checks for a KiCad 9 board before it is ordered, and a gate that releases the order files only when every check passed on those exact files. Pure Python 3 (standard library) reads the board file; KiCad's `kicad-cli` runs DRC and exports Gerbers. The JLC footprint resolver in `scripts/vendor/jlcfootprint/` is MIT-licensed upstream code (see `scripts/vendor/UPSTREAM.md`).

## What each check proves

| Check | Compares | Against (outside source) | Proves |
|---|---|---|---|
| `check_orientation.py` | the CPL placement of every assembled part | the assembler's own footprint model for that LCSC number (EasyEDA), placed the way JLC places it | each part lands on our pads with pin 1 or the + mark where our footprint has it; the CPL frame is right; CPL, BOM and board agree |
| `check_footprints.py` | our pads (multi-pad parts, plus 1-pad parts with a reference row) | land patterns transcribed from datasheets (table with page numbers), or the JLC model where the orientation check showed it on the same board | pad positions, sizes and drills match the maker's drawing |
| `check_pins.py` | each pad's net and pin name, plus every copper net's range | pin tables transcribed from datasheets, JLC's symbol labels, and `nets.csv` normal/fault ranges | pad set, pin names, normal/fault voltage within recommended and absolute maxima, every copper net has normal and fault ranges (no silent skips), required connections, floating inputs, output conflicts |
| `check_connectors.py` | connector contacts on every board | the maker's moulded + / - marks; the other end of each cable | polarity follows the physical part; the same contact of one part type never carries ground on one board and supply on another; mating pairs agree contact by contact and voltage |
| `check_bom.py` | each assembled part number (per board, and `--all` across boards) | JLCPCB's live catalogue | the catalogue part is the named MPN; stock covers the planned sets (counting `boards_per_set`, shared boards and attrition) with depth; Basic / Extended class; cost at 1, 2 and 5 sets |
| `check_drc.py` | the board | its own rules and schematic (KiCad DRC + parity), and the fab's minimum track, drill and annular rings (via and PTH) | no DRC errors, no unrouted nets, no schematic mismatch, no DRC exclusions, no feature under the fab's limit |
| `check_current.py` | connected narrow track runs and vias on nets with a continuous current | the IPC-2221 curve at the rise from the board's ambient to a copper working limit | tracks (by connected run length, not split segments) and vias carry the current; pours are flagged for a field solve; missing current table fails |
| `check_thermal.py` | power/active parts and temperature-sensitive parts | `thermal.csv` sustained workload dissipation and maker drawing temperature ratings | every power part has a cited sustained-dissipation basis (flags supply-budget-as-heat), every listed part has a real drawing temp rating (rejects "assumed"), modeled temps fit ratings, board heat fits architecture cap |
| `coverage.py` | which checks looked at each part | — | where a fault could go unseen; the fault-class table |
| `review_context.py` | — | — | writes the context file for an independent pin-by-pin review (flagging nets missing voltage/fault ranges) |
| `gate.py` | every result's recorded input hashes, staged export hashes and BOM read date | the files on disk now | the staged BOM, CPL and Gerbers are the exact ones that were checked, system checks covered the boards, stock is fresh, and sign-offs exist |

`export_jlc.py` writes the JLC BOM and CPL from the board, applying a per-part rotation and offset table. The table is a proposal; `check_orientation.py` is the evidence that it is right.

## What it does not prove

- That the circuit works: component values, loop stability, thermal behaviour, start-up order and fault behaviour need analysis, simulation and review.
- That a transcribed table is right. The pin, footprint and connector-mark tables are only as good as their transcription; cite the page for every row and confirm hand-fit connectors on the part in hand.
- That the assembler will place parts the way its public model says. Check JLC's placement preview after upload.
- That the self-consistency checks (DRC, parity, CPL against BOM) catch design errors: they catch disagreement between the board's own descriptions.
- Pulse and fault energy in copper, current in pours (needs a field solve), signal integrity, EMC, creepage for mains voltages.
- Retail (Amazon, DigiKey) stock for parts the owner buys and fits by hand.

## Tests run

`scripts/selftest.py` compares the pure-Python reader with KiCad's own `pcbnew` module on every pad, net, pin name and fab-layer centre. The checks were run on four real boards and replayed against real faults from their history; `references/replays.md` lists the results.
