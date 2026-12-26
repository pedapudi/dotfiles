# Schematic and layout fundamentals

Each item gives the physical reason, so it can be judged where it does not fit.

## Architecture and heat placement (before layout)
- **Map every heat source to its board.** Before laying out PCBs, list every power converter, linear regulator, power switch, bleed/dump resistor, and high-current connector with its sustained dissipation (typical workload and full-service case). Ask which board hosts each heat source, what temperature-sensitive parts live nearby (70 °C contacts, 80 °C USB-C jacks, 85 °C X5R caps and voltage references, derating PTCs), and whether moving a power stage to a cooled power board keeps a logic board genuinely cool. Review that heat map with the owner before freezing the architecture.
- **Subsystem blocks with narrow interfaces.** Group parts by subsystem with few nets crossing between blocks, so later moves or shrinks only touch a handful of traces.

## Schematic
- **Every pin has a decided state.** Inputs are driven or pulled; enable and reset pins have a defined level while the controlling MCU is off or in reset; unused pins follow the datasheet (float, tie, must connect, required series resistors). A floating input picks up noise and can switch a supply on.
- **Nets carry their normal and fault ranges — every net.** Keep a nets table (`nets.csv`) with every copper net's normal min/max voltage, fault min/max voltage, continuous current, and the cited basis for each number. A net missing a range is unproven, never passed.
- **Fault-case method for the voltage table.** Check each net against service faults before freezing the schematic:
  1. *Input and plug-in transients:* surge clamp peak voltage with master/enable ON **and** OFF (an "off" switch or bias transistor connected through pull-ups to the raw rail can see the full clamp peak).
  2. *Miswired or shorted harness:* reversed battery, power-to-signal wire short, open ground or a sense wire that stays live when main power disconnects (e.g., a midpoint wire hitting pack positive or applying −21 V to an op-amp input).
  3. *Fast rail collapse and E-stop:* upstream rail falling in microseconds while local bypass capacitors hold an emitter, gate, or supply node high — check reverse $V_{EB}$, $V_{GS}$, and ESD-diode discharge currents, and add clamp/isolation diodes where needed.
  4. *Power-up, power-down and cross-board back-powering:* one board powered over USB while its mate is off (body diodes or signal pull-ups back-feeding unpowered rails), or a downstream eFuse enabling while an upstream pass FET is still ramping in linear mode.
  5. *ESD at exposed connectors:* use the discharge path, clamp specifications and return layout to judge pin stress. Keep ESD test levels separate from steady net voltage.
- **Review single-part failures separately.** A failed part may destroy its stage and the loads it supplies. Check for fire, backfeed into the battery side and damage crossing a board connector when a simple resistor or clamp can stop it. This keeps the fault table focused on service events a working stage must survive.
- **Decoupling at each supply pin**, sized from the datasheet (accounting for DC bias and temperature), with its current loop to the ground pin kept short in layout. Bulk capacitance where long leads feed the board: lead inductance and a fast load step ring otherwise.
- **Protection matched to the source**: reverse polarity, inrush, surge clamp (the clamp voltage at the surge current must stay under every part's absolute maximum on that net), current limit or fuse sized to the wire and the load's real peak.
- **Pin maps come from the maker's datasheet for the exact package**, never from memory or a similar part.

## Layout
- **Small current loops.** Switching converters: place the input capacitor, switch and diode or synchronous FET as one tight loop first; keep the switch node small and away from feedback dividers. Gate drivers: driver, gate and source return together.
- **Continuous return paths.** A solid ground plane under signal and switching layers; do not route across splits. Return current flows under the track at high frequency.
- **Copper sized from current and temperature.** Width from the continuous current at the allowed rise from the hottest ambient to a working limit below the laminate's glass transition; vias counted for the current; wide pours for high current checked with a field solve.
- **Heat paths.** Thermal vias under exposed pads, copper area for parts that dissipate, airflow direction known, and temperature-sensitive parts kept away from hot stages.
- **Connectors for the hand or tool.** Place frequent-service connectors and fuses where they can be gripped, plugged and released with the board installed; give infrequent plugs tool/withdrawal clearance matching how they are serviced. Keep mechanical hardware (washers, standoffs, screw heads) clear of bare capacitor cans and live clips.
- **One footprint per physical part, drawn as the part is.** Do not make turned or mirrored copies of a footprint to suit placement; rotate the placement instead. Copies drift apart and the assembler places its own model, not yours.
- **Connector pinouts follow the moulded marks.** The + contact in the maker's drawing carries the supply on every board, so a standard lead or bench supply connects correctly. Never cross a lead or invert both ends to make a cable work.
- **Fab outline (F.Fab) is the real body**, from the maker's drawing: the placement check uses it to tell a turned part from a correct one.
- **Labels on silkscreen** for every connector (function, polarity, voltage), pin 1, test point and hand-fit part, legible at arm's length.
- **Keep edits reproducible.** On generated boards, change the source tables and scripts so each fix survives regeneration.

## Render and look
Render top, bottom and an assembly view (with 3D models where available) and look at them for things scripts miss: parts too close for a soldering iron or washer, labels under parts, connectors facing the wrong way, missing pin-1 dots, odd copper.
