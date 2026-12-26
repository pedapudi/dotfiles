# Brief for an independent pin-by-pin review

Give this brief, with `<board>` and the bracketed items filled in, to a reviewer who did not design the board (another model or person), together with `REVIEW-CONTEXT.md` from `review_context.py`. On a real project this review found wiring errors that every scripted check had passed: a 12 V connector wired against its moulded polarity marks on both boards. Treat each finding it returns as a claim and verify it against the datasheet before changing the board.

---

# Critical pin-by-pin review: <board>

## Rules
- Work in a copy of the repository. Do not delete, move or rename files, and do not run git commands that change history or the working tree. Write only `REVIEW-<board>.md` and scratch files under `scratch-review/`.
- Do not sign in anywhere, buy anything or submit forms. Reading public datasheets and vendor pages is fine.

## Purpose
[The owner's own words about what the board must do and what a failure costs: respin cost, lead time, what the board powers.] The owner wants it to work the first time. Trust nothing in the repository's notes or checks without confirming it against the part maker's datasheet. Scripted checks have missed real errors here before.

## What you have
- `REVIEW-CONTEXT.md`: the board's purpose, each subsystem's goal, and every part grouped by subsystem with value, MPN, LCSC number, footprint, the designer's notes, the board it mates with, and every pad, pin name and net with the net's voltage range.
- Design notes (claims to check): [list].
- Aids, not authorities: [pin tables, earlier audit results].
- Boards this one connects to: [board and connector pairs].

## What to do
1. **Every component, pin by pin.** For each part with more than two pins, and every polarised two-pin part (diodes, polarised capacitors, LEDs, connectors), get the maker's datasheet and cite document number, revision and page. For each pin: datasheet pin number and function for the exact package of the MPN, the footprint pad, the net, and whether that connection does what the subsystem needs. Check unconnected pins against the datasheet (float, tie, must connect; exposed pads; NC against DNC). Check that the footprint matches the MPN's package and the LCSC number is that MPN.
2. **Every passive and thermal-sensitive part in its role.** Value, voltage, current, power rating, dielectric (DC bias and temperature), and actual maximum operating temperature from the maker's drawing (do not assume 85 °C for connectors, contacts, receptacles or X5R caps) against the worst case on this board ([input range, surges, ambient]).
3. **Each subsystem meets its goal — including faults and sustained heat.** From the values and datasheets, recompute the key behaviour: thresholds, set points, timing, gains, enable logic, the state at power-up and while the controlling MCU is off or in reset, and fault behaviour (plug-in clamp peaks with master on/off, miswired or reversed harness, fast rail collapse/reverse $V_{EB}$/$V_{GS}$, back-powering when a mating board is unpowered, and ESD at exposed connectors). Review internal failures separately for fire, battery backfeed and damage across a board connector that a simple protective part could prevent. Check whether any net flagged `[NO VOLTAGE RANGE]` or `[NO FAULT RANGE]` hides an overstress. Check whether thermal assumptions use realistic sustained dissipation rather than supply budgets. Do not accept the notes' numbers; name every mismatch.
4. **Interfaces.** Each connector's pinout against the mating board or cable, including which contact the connector's moulded marks call + and which a standard lead connects it to; signal levels across the boundary; pull-ups on both ends; power and ground return.
5. **Nets as a whole.** Nets with one connection, power nets with no source, outputs driving outputs, floating inputs, pull-ups to the wrong rail, swapped differential pairs, SDA/SCL and CAN H/L swaps.

## How to report
`REVIEW-<board>.md`:
- Findings first, most severe first. **Error**: the board will not work or will be damaged; fix before ordering. **Risk**: works only in some cases, or the margin is thin. **Note**: documentation mismatch. Each finding gives the parts, pins and nets, what is wrong, the evidence (datasheet document, revision, page, table or figure), the fix, and how sure you are.
- Per subsystem: a pin table for every multi-pin part (ref, pad, datasheet pin name, net, OK or finding) and a verdict on the goal with the numbers you computed.
- What you could not verify and why.

Cover every part, not a sample. Final message under 600 words: counts of parts checked, errors, risks, notes and unverified items, and every Error and Risk in one line each.
