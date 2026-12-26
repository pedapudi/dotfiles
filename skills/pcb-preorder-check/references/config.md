# Setting up a project: pcbcheck.json and its tables

One JSON file names every board and every table. Relative paths resolve from the JSON file's folder. Results go to `out/<board>/<check>.csv` and `.json`; cross-board results go to `out/_system/`.

```json
{
  "out": "pcbcheck-out",
  "pins_dir": "pins",
  "footprint_reference": "footprint-reference.csv",
  "connector_marks": "connector-marks.csv",
  "mates": "mates.csv",
  "easyeda_cache": "easyeda-cache.json",
  "orientation_manual": "orientation-manual.csv",
  "accepted": "accepted.csv",
  "signoff": "signoff.csv",
  "fees": {"extended_per_type": 3.0, "setup": 8.24, "stencil": 1.55},
  "planned_sets": 5,
  "max_bom_age_days": 1,
  "current": {"copper_limit_c": 130},
  "boards": {
    "power": {
      "pcb": "kicad/power/power.kicad_pcb",
      "boards_per_set": 1,
      "parts_csv": {"path": "power/parts.csv", "columns": {"assembled": "populate", "hand_fit": "hand_fit", "mpn": "mpn", "lcsc": "lcsc"}},
      "nets_csv": "power/nets.csv",
      "thermal_csv": "power/thermal.csv",
      "offsets": "power/rotation_offsets.csv",
      "current": {"ambient_c": 50},
      "thermal": {"max_board_w": 15.0},
      "review": {"purpose": "...", "goals": {"BUCK": "12 V at 8 A from 30-58.8 V ..."}, "notes": ["power/DECISIONS.md"]}
    }
  }
}
```

Without a `parts_csv`, part data comes from the KiCad footprint fields (`MPN`, `LCSC`, `Subsystem`) and attributes: a footprint with the DNP or exclude-from-BOM attribute is not assembled. `fields` at the top level renames those field names if the project uses others.

Set `parts_csv.columns.hand_fit` to the column that flags parts the owner installs. Values `1`, `yes` and `true` are affirmative by default (`parts_csv.hand_fit_values` overrides them). The flag excludes the part from assembly and puts its MPN in the hand-fit list. Other unassembled parts appear under `unpopulated`.

The gate compares the recorded input hashes and requires thermal and system supply by default. Set `planned_sets` globally or per board (default 5). Stock must cover those sets times `boards_per_set`, including assembly minimums and part losses.

## Tables

All tables are CSV with a header row. Each row that states a fact about a part carries a `source`: document, revision, page and figure.

**`pins/<MPN>.csv`**, one per part type, file name = MPN with characters outside `A-Za-z0-9._-` replaced by `_`:
`pin,datasheet_name,type,abs_max_v,abs_min_v,required,source[,rec_max_v,rec_min_v]`
- `type`: power_in, ground, input, output, bidir, open_drain, analog, passive, nc, exposed_pad.
- limits in volts against the part's ground, or relative as `VIN+0.3` (reported for review).
- `required`: `;`-separated: `gnd`, `must not float`, `pull-up`, `pull-down`, `leave open`, `tie to <pin or net>`, or free text (reported for review).
- A source starting `UNSURE:` is reported for review.

**`nets.csv`**, one per board: `net,normal_min_v,normal_max_v,fault_min_v,fault_max_v,basis,i_cont_a,i_peak_a,class,i_basis`. Each copper net needs normal and analysed fault bounds. Use `same` in `fault_min_v` or `fault_max_v` to copy that bound from normal operation after checking the faults. A blank bound is `UNPROVEN`, including on ground. Use `basis` to cite the analysis. `i_cont_a` is the continuous current for the copper screen.

**`thermal.csv`**, one per board (scaffold with `check_thermal.py <cfg> <board> --init <path>`): `ref,p_sustained_w,p_full_service_w,workload_basis,t_max_c,t_source,t_modeled_c,model_source`. Every power-dissipating part needs realistic sustained watts with a cited workload/duty basis (never a raw supply budget) and its actual rated maximum temperature from the maker's drawing (`assumed` is rejected). Wildcards (`POGO_XIAO*`) cover groups of identical temperature-sensitive parts.

**`footprint-reference.csv`**: land patterns transcribed from the maker's drawing. Row syntax is in the docstring of `check_footprints.py`. A locating-hole row uses `npth` and gives the drawing's minimum hole diameter in `drill`. Key rows by MPN where possible: an MPN row checks whichever footprint each part with that MPN uses, which also catches a wrong footprint choice.

**`connector-marks.csv`**: `part,x,y,mark,source`. `part` is an MPN or footprint name; `x,y` is the marked contact's centre in the footprint frame (KiCad, Y down); `mark` is `+`, `-`, `peg` (locating feature that pins the frame) or `pin:N`. Read the marks from the maker's drawing and confirm them on a part in hand before soldering.

**`mates.csv`**: `board_a,ref_a,board_b,ref_b,map,expect,note`. `map` is `marks` (pair contacts by the physical marks, for a standard lead), `pads` (pad n to pad n) or explicit `1=2;2=1`. `board_b` = `external` checks one side against `expect` (`+=pwr;-=gnd`) for a bought cable or device.

**`rotation_offsets.csv`** (per board): `key,offset_deg,dx_mm,dy_mm[,note]`. The key is a reference, LCSC number, MPN or footprint name, looked up in that order. It converts our footprint's frame to the assembler's model. `check_orientation.py --suggest` proposes rows; the check is the evidence.

**`orientation-manual.csv`**: `board,ref,cpl_rot,evidence`: a person's judgement for one placement at one rotation, for parts the check cannot decide. Include a row for a symmetric shunt with directional `I+`/`I-` labels. A rotation change voids the row.

**`accepted.csv`**: `board,check,item,evidence`: a judged exception. `item` is `REF.PIN` or `NET:<net>` for pins, the net for current, the LCSC number or reference for BOM/supply, `ref` or `__board_heat__` for thermal, `board:ref:contact` for connectors (board `_system`). Evidence names the calculation or finding that justifies it. `INSUFFICIENT STOCK` (stock < planned need) requires evidence starting with `shortfall:` or `consign:`. DRC accepts no exceptions: fix the board or its rules.

**`signoff.csv`**: `board,item,by,date,evidence[,pcb_sha256]`: the checks a person does. Defaults: `render-review`, `independent-review`. `by`, `date` and `evidence` must be non-empty; when `pcb_sha256` (at least 8 hex chars) is given, `gate.py` verifies it matches the current board file.

## Fees and limits

`fees` (USD per order) and `fab_limits` (mm) default to JLCPCB as read in 2026-12; the defaults and their sources are at the top of `check_bom.py` and `check_drc.py`. Confirm them in the live quote and capability page; set them per board when a board uses a different stack (2 oz copper forces Standard assembly at JLC).
