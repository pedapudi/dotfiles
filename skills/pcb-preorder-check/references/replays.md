# Validation on real boards and replayed faults

The scripts were developed on four boards of a legged-robot power and logic system (KiCad 9; a 6-layer 60 A motor power board, a 6-layer 12 V buck board, a 6-layer logic board with USB hubs and MCU modules, and a 4-layer motor connector breakout). Each known fault below reached the order files of that project at some point and was found by a person or an independent reviewer before ordering. Each replay runs the current script on the faulty files and must fail; the same script must pass the corrected board.

## Board reader

`selftest.py` compares the pure-Python reader with KiCad's `pcbnew` on all four boards: 810 footprints, 2,503 pads and 27,438 random hit-test points; largest position error 0.000000 mm; nets, pin names and fab-outline centres agree.

## Export

`export_jlc.py` reproduces the project's own fab export (written independently) byte for byte, apart from line endings, on the CPL and BOM of two boards.

## Faults replayed

| Fault | What happened | Inputs | Result |
|---|---|---|---|
| Fuse clips turned | Six left-side blade-fuse clips were drawn as a separate turned footprint; JLC's body sat 1.45 mm off our outline | the board, CPL and BOM from before the fix (git history); and the current board with the clip offset set to 270 degrees | `check_orientation.py`: the 6 left clips (12 with the forced offset) BODY TURNED. The current board passes |
| Power MOSFET shifted | JLC's TOLL package origin sits 1.43 mm toward the tab; the offsets table had dx 0 | board and offsets before the fix; and the current board with dx 0 | 7 parts PADS WRONG (every lead lands on no copper); the historical run also shows a D2PAK diode with no vendor model (NO VENDOR DATA), which was the other fault in that review |
| CPL frame | An earlier export wrote Mid Y as board height minus y | the current CPL with Y moved by the board height | FRAME, median 69.00 mm |
| Buck controller footprint | A hand-drawn VQFN-20 had its side pads half a pitch off the real package; DRC, parity and the pin-name check all passed it | the board before the fix, with the land pattern transcribed from the maker's datasheet (TI SNVSB32B p.56) | `check_footprints.py` FAIL: pads cover 0 % of the maker's land; `check_orientation.py` PADS WRONG on the same board. The current board passes both |
| 12 V connector inverted | Both ends of a 12 V XT30 lead were wired against the moulded +/- marks on purpose, so a straight lead worked but any standard lead or bench supply reversed the rail | both boards before the fix | marks check: 4 FAIL (+ on ground and - on 12 V at both ends); same-part check: the two identical outlets on one board had opposite polarity. A mating check by pad number alone passes this fault |
| XT30 signal holes undersized | `XT30PW-2P2-M` pads 3 and 4 drilled 0.9 mm for 0.6 × 0.6 mm (0.85 mm diagonal) pins | `pdn2/superseded/before-xt30-holes/` | `check_footprints.py`: FAIL (`drill 0.9 under 0.95 (pin section 0.85)`); also refuses to borrow the current board's `orientation.csv` when `--pcb` differs |
| Missing net/fault voltage ranges | New nets (`OVP_CSP`, `TEMP_ALERT` on `pdn2`; `RGB_BUF_Y` + 180 fault ranges on `logic`) omitted from `nets.csv` | `pdn2` and `logic` with incomplete nets tables | `check_pins.py`: `UNPROVEN` (blocking FAIL) instead of silent pass |
| Budget-as-heat & assumed 85 °C temp limits | Thermal table charging supply budgets as continuous heat with `"assumed 85 C"` part limits | `logic` board with bad vs realistic 2026-12-10 `thermal.csv` | `check_thermal.py`: FAIL (`UNPROVEN` on assumed sources, `UNPROVEN` on a budget used as the workload, FAIL on architecture heat cap) on bad table; PASS on realistic sustained table |
| Gate tamper & staleness checks | Modified staged Gerber, edited `.kicad_pro`, 9-day-old BOM read date, wrong `pcb_sha256` sign-off, subset `connectors.json` | clean `breakout6` release with one fault injected per run | `gate.py`: releases clean board, refuses all five tampered/stale cases |
| Wrong conclusions from a simulator / narrow split trace | Ten 2 mm narrow trace segments (20 mm total) and a reversed symmetric `VIN`/`VOUT` part | synthetic unit tests | `check_current.py` sums connected runs (FAIL); `check_orientation.py` compares full canonical pin names (FAIL) |

## Interpreting the results

Compare fault-specific rows and rerun on the corrected board. The current files and source tables may contain unrelated open findings. A clean release test also needs a complete inventory of staged files, current stock evidence and signed review items.
