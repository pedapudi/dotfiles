---
name: pcb-preorder-check
description: Use before ordering any PCB or PCB assembly (JLCPCB or another fab), before exporting or uploading Gerber, BOM or CPL (pick-and-place) files, and whenever someone asks whether a KiCad board is ready to order, why a check missed a fault, or how to prove a footprint, pin map, part rotation, connector polarity, stock or copper current. It runs scripted checks of a KiCad 9 board against outside sources (datasheet tables, the assembler's own part models and catalogue, the fab's limits), a cross-board connector check, an independent-review context, and a gate that releases order files only when every check passed on those exact files.
---

# PCB pre-order check

Use the scripted checks and independent review to catch known assembly and circuit faults before ordering a KiCad 9 board. Release the order files after the required checks pass on the same inputs.

Read `README.md` for what the checks prove and what they do not. Read `references/check-catalogue.md` for each check's outside source and blind spots, `references/config.md` to set up a project, and `references/replays.md` for the real faults the scripts were tested against.

## Method

1. **Name the evidence for each check.** Compare against the maker's pin table, the assembler's placement model, the physical connector marks, the catalogue or the fab limits. Use schematic parity and file hashes to verify consistency between files.
2. **Replay a fault the check must catch.** Use a historical board, shifted part or missing table row. A check needs to distinguish the fault from the correct case. Mark missing evidence `UNPROVEN`.
3. **Read each board description separately.** Check pin connections against the datasheet and voltage ranges, footprint pads against the land pattern, and placement against the assembler's model. Check stock shared across all boards and confirm that the thermal model uses sustained loss and the maker's temperature ratings.
4. **Keep one footprint per physical part.** Turn the placement when needed. Turned footprint copies can drift from the assembler's placement model.
5. **Record exceptions with evidence.** Give the reason and source in `accepted.csv`. A stock shortfall needs a recovery plan stating how the order gets the missing parts. See `references/config.md`.
6. **Release the checked files.** Run the gate on current evidence, including system supply and thermal checks by default. Sign off the renders and independent review. The gate compares board and input hashes, staged files, board coverage and stock dates.
7. **Review the result as the designer.** Verify each independent finding against its source. State which configuration passed, what the checks establish and what remains uncertain for fabrication or power-up. Revisit affected evidence when the installation changes, even if the board files are identical.

## Running it

```
python3 scripts/run_checks.py pcbcheck.json            # every board in the config, then coverage and the gate
python3 scripts/check_pins.py pcbcheck.json logic      # any check alone
python3 scripts/review_context.py pcbcheck.json logic  # context file for the independent review
```

Network checks (BOM stock and price; `check_orientation.py --fetch` for the assembler's part models) read public catalogue pages only, paced. DRC on a large board takes seconds to minutes; look at the machine load first on a shared machine.

## Teaching while checking

When the owner is not an electronics specialist, explain each failing row in one or two plain sentences: what the fault would do to the built board ("the regulator would be soldered turned 90 degrees, so its input pin lands on ground"), and what the fix is. Ask the owner only for things they know and the files cannot tell: which cable they will use, what they will fit by hand, how many sets they will build, what a part in hand looks like.

## What still needs a person

- Transcribing datasheet tables (pins, land patterns, connector marks), with page numbers. Compare the transcription with the JLC symbol labels as a second reading.
- The assembler's own placement preview after upload, before paying.
- The circuit itself: values, stability, thermal behaviour, fault behaviour. Use analysis, simulation and the independent review (`review_context.py` with `references/review-brief-template.md`).
- A render review of top, bottom and assembly views.
- Confirming the + mark on a hand-fit connector in hand before soldering it.
