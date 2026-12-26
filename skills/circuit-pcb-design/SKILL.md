---
name: circuit-pcb-design
description: Use when designing, changing or reviewing an electronic circuit or printed circuit board, from requirements to an order ready for a fab and assembler, especially in KiCad with Python scripts and JLCPCB assembly. Covers the requirements interview with an owner who may not be an electronics specialist, part selection for supply and cost at 1-5 sets, schematic and layout fundamentals, validation without lab equipment, and handing over to the pcb-preorder-check skill before ordering. Also use when briefing another agent to do any of these.
---

# Circuit and PCB design

A board is well designed when every part, value, track and rule can be traced to a requirement or a physical limit, the parts can be bought in the quantity needed, and the board has been shown to work before money is spent on it. This skill gives the method. The `pcb-preorder-check` skill holds the scripted checks and the release gate; use it before every order.

## Method

1. **Requirements first, in the owner's words.** Record what the board powers or controls, its cables, operating and fault conditions, enclosure, build quantity, and who solders what. Keep the owner's reason beside each derived requirement. Use `references/requirements-interview.md`.
2. **Derive limits from the part and the load.** Cite the operating and fault limits, temperature derating and the source of each value. Size parts for the load's real peaks. A 10–20% current margin can cover uncertainty in an analysed worst case. Use the uncertainty and failure mechanism to choose the margin.
3. **Plan the installed assembly.** Before fixing placement, trace current and return paths, heat flow, cable bends and service access. Separate shared interfaces from installation-specific loads and cooling. When removing a function, check where its work goes during operation, faults and restart.
4. **Check stock alongside ratings.** Count copies per set, demand shared across boards and assembler losses. Prefer stocked JLC Basic and already-used parts, then Preferred Extended. Justify each new Extended type by need and price it at the actual quantity. Check what the owner can buy and solder. Use `references/part-selection.md`.
5. **Build the schematic and layout from physics.** Derive normal and service-fault voltages from the circuit. Review internal failures separately for fire, battery backfeed and cross-board damage a simple part could prevent. Lay out short current loops, continuous returns, sized copper, cooling paths and accessible connectors. Use one footprint per physical part and follow the connector's moulded marks. Use `references/design-and-layout.md`.
6. **Validate before ordering.** Use the board's netlist to simulate operating and fault waveforms. Model sustained losses and cite the maker's temperature limits. Run `pcb-preorder-check`, get an independent pin-by-pin review and inspect assembly renders. Verify pinouts and thresholds before fabrication. Use `references/validation-without-a-lab.md`.
7. **Converge.** Close a decision when evidence shows its requirement is met. If the fix keeps growing, revisit the requirement.

## Teaching the owner

Assume the owner is not an electronics specialist and wants to learn along the way.
- Ask about loads, cables, enclosure, build count and hand-soldering in plain language. Explain unfamiliar terms as they arise.
- At meaningful milestones, explain what was decided and what the owner will notice. For example, “This capacitor supplies the first brief burst of current when the motor starts, so the 12 V rail stays up.” Bring forward decisions the owner can make about cost, size and service access.
- When a check fails, explain what the fault would do to the built board and what the fix costs.
- Maintain a short plain-language glossary in the project's notes for terms the owner meets (`references/requirements-interview.md` has a starter list).

## Briefing another agent

Give the agent the owner's words, the method and the concrete failure you are concerned about. Read intermediate evidence. Test alternatives the agent ruled out and verify its claims against primary sources. `references/lessons.md` lists the real failures behind these principles.
