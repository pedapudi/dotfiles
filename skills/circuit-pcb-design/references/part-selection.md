# Part selection: function, supply and cost

## Order of preference
1. **JLC Basic parts.** Kept loaded on the machines, deep stock, no per-type loading fee. Most resistors, capacitors, common diodes, small MOSFETs and jellybean logic exist as Basic.
2. **Preferred Extended.** No loading fee on Economic assembly (confirm on the live record; parts move out of Preferred without notice).
3. **Extended**, with a stated reason (no Basic part meets the requirement). Each Extended type costs a loading fee per order (about $3 at JLC in 2026-12), whatever the quantity.
4. **Hand-fit parts** for through-hole connectors, large capacitors and fuse holders, when the owner solders them: this removes a loading fee but costs the owner's time per joint. Keep hand-fit joints few, through-hole, and easy to buy from the owner's preferred retailer.

## Supply at selection
- Check live stock at the same time as electrical and thermal ratings. A part whose live stock cannot cover the planned build quantity (sets × boards per set, summed across every board that shares the part, plus assembler attrition and minimum order quantity) is **not a candidate**, however well its rating fits.
- Check that stock covers the planned order including assembly losses. Treat stock below three times need as thin. Three times need is a working guess for other buyers drawing from the reel before the order is placed. Prefer multiple sources where possible.
- Before accepting a thin-stock part, do two checks: (1) widen the search (other makers, major distributors for hand-fit THT, alternative mechanical stacks) and (2) ask whether the requirement pushing you into a scarce part is real — for example, an overstated thermal model or an unnecessary heat source on that board.
- Record a verified drop-in alternate for every Extended part (same footprint, pinout and governing ratings checked against its datasheet), and re-read stock on the order day (`check_bom.py`).
- Catalogue listings, package sizes and price tiers do not prove stock; read the live inventory count and check the maker's drawing for physical details catalogue fields often get wrong (such as installed height vs total pin length, or temperature rating).

## Cost at the real quantity
At 1–5 sets, setup, stencil, loading and bare-board fees often dominate. A $3 loading fee needs 15 assembled boards to recover a $0.20 per-board saving. Report the cost at the owner’s planned quantities and account for the assembly minimum. On 6 layers, JLC's Economic assembly needs ENIG and a standard stack; 2 oz outer copper or OSP finish forces Standard assembly (about $24+ more per design in 2026-12). Confirm all fees in the live quote.

## Ratings
- **Voltage:** the part's absolute maximum must exceed the net's analysed fault maximum (surge clamp voltage, highest charge, miswired harness); the recommended operating range must cover normal operation. Ceramic capacitors lose capacitance under DC bias and temperature: read the maker's bias curve.
- **Current and heat:** size electrical capacity for the real load peaks and supply budgets, and size thermal behaviour for the **sustained** workload dissipation at the hottest ambient (from the datasheet's thermal resistance on a board like yours). Do not feed a supply budget into a thermal model as continuous heat.
- **Temperature ratings:** read every part's actual maximum operating temperature from its own datasheet or drawing — never assume 85 °C (connectors, spring contacts, LEDs, USB-C receptacles and X5R capacitors are often rated 70 °C or 80 °C, and PTCs derate steeply with temperature).
- **Margin:** use the maker’s derated rating at board temperature. Choose current margin from the uncertainty in the load estimate. A well-characterised load may need 10–20%.

## Footprints and pin maps
Use the maker's package drawing for the exact orderable part number; packages with the same name differ between makers. Prefer the KiCad library footprint when it matches the drawing; draw a custom footprint only when it does not, and transcribe the drawing's land pattern into the footprint reference table with the document, revision and page number so `check_footprints.py` can compare it.
