# Requirements interview

Ask in plain language, a few questions at a time, and write each answer down in the owner's words with the number you derive from it. Where the owner does not know, propose a value with its plain reason and mark it as an assumption to revisit. Gloss any electrical term in a few everyday words rather than expecting specialist knowledge.

## What the board does
- What does this board power or control? What would you see if it worked?
- What plugs into it, and what does it plug into? For each: the connector or cable you already have, and whether a standard off-the-shelf lead must work with it.
- What must never happen? (A motor running away, a battery fire, a computer losing power without warning, an expensive board ruined by a blown fuse.)
- What happens when it fails? What does a respin cost you in money and weeks?

## Power
- Where does power come from: battery (chemistry, cell count, connector), wall adapter, USB? Lowest and highest voltage, including a full charge and a nearly flat pack.
- What loads, and how much current each draws steadily (normal running, which sets heat) and at peak (brief spikes like motor stall, startup surge, or radio transmit, which size switches and protection)? Size for the real peaks; do not cap the loads to save a part.
- Faults to survive: battery plugged in backwards, plugging in live ("hot-plugging"), a shorted output cable, braking energy pushed back from motors ("regeneration"), a wire or plug pulled out while running, or a miswired harness.

## Environment, heat and mechanics
- Where does the board live: enclosure size, airflow, hottest outside air temperature, vibration, water?
- Which boards do you expect to stay cool (for example a logic or sensor board) and which are expected to carry heat sinks or airflow (power conversion)?
- Mounting holes, board outline, connector positions and which way cables leave. Which plugs or fuses will you unplug often by hand, and which only rarely during disassembly (where pliers or removing a cover is fine)?

## Making and buying
- How many complete sets will you build, and does one set use more than one copy of any board? (Price for 1–5 sets unless told otherwise; per-order setup and part-loading fees dominate at low volume.)
- Which parts are you willing to solder by hand? (Through-hole parts with a few big legs are the usual limit; tiny surface-mount parts go to the assembler.)
- Where do you prefer to buy parts you fit or replace yourself (for example Amazon Prime, DigiKey, Mouser)?
- Which fab and assembler? (Default JLCPCB with Basic parts first.)
- What tools do you have for testing? (Often only a multimeter and a fixed bench supply; no oscilloscope or electronic load.)

## Interfaces to software
- Which microcontroller or computer talks to the board, over which bus, at what logic voltage? Read the module's manual for its port and controller counts before sizing interfaces.
- What must the software be able to read (voltages, currents, temperatures, fault flags) and control?

## Writing it up
Record the answers as a requirements table: requirement, the owner's words, the derived number, its source or reasoning, and hard or soft. Each later design decision cites a row of this table.

## Starter plain-language glossary (copy into project notes as terms come up)
- **Absolute maximum:** the electrical or temperature limit above which a part can be permanently damaged, even briefly.
- **Recommended operating range:** the narrower range where the maker guarantees the part works as advertised.
- **Basic / Preferred / Extended part:** at JLCPCB, Basic parts stay loaded. Preferred Extended parts can avoid the loading fee. The quote charges for each other Extended type once per order.
- **Footprint (land pattern):** the copper pads and drill holes on the PCB where a part's pins are soldered.
- **CPL (pick-and-place file):** the coordinate and rotation table that tells the assembly machine where to place each part.
- **DRC (Design Rule Check):** KiCad's automated check that copper gaps, track widths and connections obey the rules set in the project (consistency, not correctness against the real part).
- **Supply budget vs sustained heat:** the maximum power a regulator is sized to deliver versus the average watts actually turned into heat inside the enclosure during normal operation.
