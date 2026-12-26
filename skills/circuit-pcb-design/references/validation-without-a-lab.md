# Validation without a lab

Assume the owner has a multimeter and a fixed bench supply, and no oscilloscope, electronic load or thermal camera. Bench tests that need more equipment will not happen; replace them before ordering. Never defer pinouts, thresholds, voltage ratings or wiring correctness to a bench test — settle those from datasheets, math and simulation before money is spent.

## Before ordering
1. **Analysis from datasheets with realistic inputs.** Compute set points, thresholds, timing, loop compensation, sustained power dissipation and junction/component temperatures at the worst case. Cite document, revision and page for every datasheet number.
   - **Thermal models use sustained dissipation, never supply budgets.** Size a regulator for its supply budget, but feed its thermal model the realistic sustained workload (with cited duty cycles, efficiency curves, and datasheet currents) plus a separate full-service scenario if applicable. Record every power-dissipating part's sustained watts, basis and actual rated temperature in `thermal.csv` (`check_thermal.py`).
   - **Keep one source of truth for rail tolerances and constants.** Import shared rail bands from one module or table so analysis scripts cannot drift from the actual BOM values.
2. **Simulation from the real netlist.** Generate SPICE decks (ngspice) with maker models from the board's real schematic/netlist table — not a hand-retyped toy circuit — and exercise real operating and fault waveforms (start-up ramps with downstream loads attached, load steps, plug-in clamp pulses with enable on and off, fast rail loss, miswired/reversed harness). Simulation reads only the netlist: it cannot see a footprint drawn wrong or a part placed turned. Those need the pre-order checks.
3. **Field solve for copper.** DC current density and temperature rise in pours and planes for the high-current load cases.
4. **Four descriptions of the board, four outside-truth checks.** Netlist against datasheet pins and complete voltage ranges, footprint against land pattern, placement against the assembler's model, part number against live catalogue stock for the planned sets (`pcb-preorder-check`). Before trusting any pass, ask: *what wrong board would also pass this check?*
5. **Independent pin-by-pin review** by a reviewer who did not design the board, with `review_context.py`. Treat every finding as a claim and verify it against the maker's datasheet before acting.
6. **Cheap bare-board coupons** for physical doubts only real hardware can settle (a tight pogo-pin or footprint fit, connector pull-out force, mechanical stack tolerance), ordered bare for a few dollars before committing to an expensive assembled board.
7. **Write the analysis down** with a README and a report a third party could audit: inputs, method, result, uncertainty and primary sources.

## Bench checks a meter and fixed supply can do, after assembly
Reserve bench checks for assembly verification and genuinely unpublished external physics (such as an unmeasured motor's input capacitance or a hand-fit connector's moulded mark):
- Before power: resistance from each supply rail to ground (no short; compare with expected load), continuity of each connector pin to its net, polarity of each hand-fit power connector against the physical moulded mark and the actual lead you will use, and any required module prep (such as cutting default bus-termination jumpers).
- At first power, measure idle current and each rail. If the supply has an adjustable limit, use the expected startup current to choose it, then check idle draw after startup.
- Enable each block in turn and read its rail, idle current, and the board's own telemetry (voltage, current and temperature sensors) over its bus — the on-board MCU is a built-in instrument.
- Check heat via on-board temperature sensors (touch test only where voltages and temperatures are safe).

## When validation finds a problem
Find how the error entered the design (a hand-drawn footprint, a copied pinout, a missing net range, a budget used as heat) and fix the process that let it through, as well as the instance. Add a replay of the fault to the checks.
