# Lessons from a real project

These come from four boards of a legged-robot power and logic system and checked before ordering at JLCPCB. Each fault below reached the order files and was caught before ordering, several only after the owner asked why the checks had not found them.

## Faults and how they entered

| Fault | How it entered | What would have caught it earlier |
|---|---|---|
| Buck controller footprint with side pads half a pitch off the real package | Hand-drawn footprint from a similar package; checks compared the footprint with the schematic, not with the datasheet | Land-pattern check against the maker's drawing (`check_footprints.py`) |
| Power MOSFETs placed 1.43 mm off their pads | JLC's model for the package has its origin toward the tab; the offsets table assumed the package centre | Placement check against the assembler's own model (`check_orientation.py`) |
| Blade-fuse clips turned 180 degrees on one side | A second, turned copy of the footprint was drawn for the left-hand clips | One footprint per physical part; body-outline test in the placement check |
| CPL Y written as board height minus y | Export used a different frame from JLC's | Frame test in the placement check |
| 12 V connector wired against its moulded + mark on both boards | The pinout was chosen to make a straight lead work; a standard lead or bench supply would reverse the rail | Polarity against the maker's marks; same-part check across boards (`check_connectors.py`) |
| Wrong conclusions from a simulator | Simulation reads only the netlist (cannot see placement/footprints) and simplified models omitted real fault loads and node voltages | Separate checks for each board description; netlist-derived SPICE exercising real fault waveforms |
| Logic board looked hot (~21 W vs ~6.5 W actual sustained) and nearly forced part swaps | Thermal model charged each module its supply *budget* (5 V × 200 mA) and CAN PHYs/USB switches their worst-case/fault currents as continuous heat; part temp limits were assumed 85 °C instead of read from drawings (70 °C contacts, 80 °C USB-C) | Separate supply budgets from sustained heat (`check_thermal.py`); read every part's temperature rating from its drawing; explicit architecture heat-placement check |
| Spring contact swapped to a part with 94 in stock against 160 needed for 5 sets | Focus on meeting a temperature rating pushed supply down to a footnote instead of a pass/fail gate | Supply as pass/fail at selection against planned sets × boards per set + attrition (`check_bom.py`), and removing the root cause (overstated heat) before accepting thin stock |
| 60 V switch exposed to 97 V on plug-in and op-amp input exposed to 58 V / −21 V on harness fault | 31 newly added nets had no entries in `nets.csv`, and `check_pins.py` passed missing net ranges silently as REVIEW | Fail (block) on any net missing a normal or fault voltage range (`check_pins.py`); walk every net through the five-class fault checklist |
| 5 V USB power conversion (~3–7 W) placed on the logic board | Heat sources were not mapped to boards at architecture time, putting hot converters next to 70 °C contacts and 80 °C receptacles on a board expected to run cool | Architecture heat-placement review before layout |

## Method failures behind them
- **A check compared the design with itself.** A pass from such a check shows consistency, never correctness. Each check needs an outside source.
- **A check passed a case it could not tell apart — or passed missing data silently.** The pad-fit test passed turned symmetric parts; the pin check passed nets with no voltage range; the current check passed a board with no nets table. Ask which wrong board or missing input would also pass.
- **Rules stood in for understanding.** A rule copied without its purpose was applied where it did not fit, or blocked a better design; caution written as a hard bound burdened later work. Keep each rule's purpose, state uncertainty honestly, and judge from the purpose.
- **Agent output was relayed, not reviewed.** Findings and rejections from delegated agents were passed on without being tested. Review as the accountable designer: test what was ruled out, check supply and cost at the real quantity, verify claims against datasheets.
- **Supply budgets confused with sustained heat.** Budgets size regulators and fuses; thermal models need realistic sustained workloads with cited sources.
- **Supply treated as a tie-break instead of pass/fail.** A rating fix that cannot be bought for the planned build count is not a valid candidate.
- **Habitual margins.** 2x margins and a 25 mm spacing rule cost board area and parts without a mechanism behind them. Use the physical bound and choose a margin that covers the estimated uncertainty.
- **Bench plans the owner could not run.** Tests needing an oscilloscope and electronic load would never happen, and pinout/threshold checks belong before ordering; research and analysis replaced them.
- **Pricing at the wrong quantity.** Prices at 10+ sets hid the per-order fees that dominate at 1–5 sets.

## What worked
- Generated boards from tables and scripts, so fixes applied everywhere and could be re-checked.
- An independent pin-by-pin review with full context found errors every script had passed.
- Recording each judged exception with its evidence, so a reviewer could re-check the judgement.
- A gate that refuses order files unless the checks ran on those exact files.
