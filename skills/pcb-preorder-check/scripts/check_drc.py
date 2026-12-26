#!/usr/bin/env python3
"""KiCad DRC with schematic parity, run on a copy, plus the board's smallest features against the fab's limits.

Two different truths:
  KiCad DRC + parity  the board against its own rules and its own schematic. It proves the copper is
                      consistent with the netlist and the clearances the designer set; it does NOT prove
                      the rules are right for the fab or that the schematic is right.
  fab limits          the smallest track, gap-free via drill, via annular ring and plated-hole drill found on
                      the board, against the fab's published capability (config 'fab_limits', JLC defaults
                      below, read from jlcpcb.com/capabilities 2026-12; confirm for other fabs and stacks).
Blocks on: DRC errors, unconnected items, parity issues, DRC exclusions in the project (they hide
violations), and features under the fab limits. Warnings are listed by type for a person to read
(--strict blocks on them too).

The DRC runs on a copy of the board folder under the output folder, so a source tree is never touched.
Large boards take minutes: look at the machine load first.

usage: python3 check_drc.py <pcbcheck.json> <board> [--pcb F] [--strict] [--tag T]
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

FAB_LIMITS = dict(  # mm; JLC 2-6 layer standard capability (jlcpcb.com/capabilities/pcb-capabilities, read 2026-12)
    min_track=0.09,           # 1 oz outer, multilayer: 3.5 mil; 0.127 on 2 layers and on 2 oz
    min_via_drill=0.15,       # multilayer: 0.15 (2 layers 0.3)
    min_via_annular=0.075,    # (diameter - drill) / 2; JLC asks 0.1-0.15 where possible
    min_pth_drill=0.2,
    min_pth_annular=0.15,     # multilayer 1 oz absolute minimum, JLC capability table
    source='JLCPCB PCB capabilities, multilayer 1 oz, read 2026-12; set fab_limits in the config for other fabs or 2 oz',
)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--pcb'); ap.add_argument('--tag', default='')
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--no-schematic', action='store_true', help='allow running DRC without a schematic (parity skipped)')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config)
    bcfg = cfg.boards[a.board]
    src = Path(a.pcb or cfg.p(bcfg['pcb']))
    limits = {**FAB_LIMITS, **(cfg.raw.get('fab_limits') or {}), **(bcfg.get('fab_limits') or {})}
    parent = cfg.out / a.board
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f'drc-work{a.tag}-', dir=parent))
    stem = src.stem
    drc_inputs = {'pcb': src}
    for f in pcbmodel.drc_companions(src):
        drc_inputs[f'drc:{f.name}'] = f
        if f.is_dir():
            shutil.copytree(f, work / f.name)
        else:
            shutil.copy2(f, work / f.name)
    pcb = work / src.name
    shutil.copy2(src, pcb)
    rpt = work / 'drc.json'
    blocking, notes = [], []
    has_sch = (work / f'{stem}.kicad_sch').exists()
    cmd = ['kicad-cli', 'pcb', 'drc', '--format', 'json', '--all-track-errors', '--severity-all', '-o', str(rpt), str(pcb)]
    if has_sch:
        cmd.insert(5, '--schematic-parity')
    elif a.no_schematic or bcfg.get('allow_no_schematic'):
        notes.append('no schematic beside the board: parity not checked (explicitly allowed)')
    else:
        blocking.append('no schematic beside the board: schematic parity was not checked (pass --no-schematic only if intentional)')
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0 or not rpt.exists():
        print(p.stdout, p.stderr); sys.exit(2)
    data = json.loads(rpt.read_text())
    v = data.get('violations', [])
    by = Counter((x['severity'], x['type']) for x in v)
    errors = sum(n for (s, _), n in by.items() if s == 'error')
    warnings = sum(n for (s, _), n in by.items() if s == 'warning')
    unconnected = len(data.get('unconnected_items', []))
    parity = len(data.get('schematic_parity', []))
    if errors:
        blocking.append(f'{errors} DRC errors: ' + ', '.join(f'{t} x{n}' for (s, t), n in by.most_common() if s == 'error'))
    if unconnected:
        blocking.append(f'{unconnected} unconnected items')
    if parity:
        blocking.append(f'{parity} schematic parity issues')
    if warnings and a.strict:
        blocking.append(f'{warnings} DRC warnings (--strict)')
    pro = work / f'{stem}.kicad_pro'
    if pro.exists():
        excl = json.loads(pro.read_text()).get('board', {}).get('design_settings', {}).get('drc_exclusions') or []
        if excl:
            blocking.append(f'{len(excl)} DRC exclusions in the project: each hides a violation; remove them or record the judgement in accepted.csv')
    # smallest features against the fab
    board = pcbmodel.read_board(src, a.board)
    feats = {}
    if len(board.copper_layers) == 2:
        default_pth = (cfg.raw.get('fab_limits') or {}).get('min_pth_annular', 0.18)
        limits['min_pth_annular'] = (bcfg.get('fab_limits') or {}).get('min_pth_annular', default_pth)
    if board.tracks:
        feats['min_track'] = min(t[2] for t in board.tracks)
    if board.vias:
        feats['min_via_drill'] = min(x[4] for x in board.vias)
        feats['min_via_annular'] = min((x[3] - x[4]) / 2 for x in board.vias)
    pth, pth_ann = [], []
    for part in board.parts.values():
        for q in part.pads:
            if q.drill and q.kind == 'thru_hole':
                dx = q.drill[0]
                dy = q.drill[1] if len(q.drill) > 1 else dx
                pth.append(min(dx, dy))
                if q.copper:
                    ox, oy = q.drill_offset
                    pth_ann.append(min((q.w - dx) / 2 - abs(ox), (q.h - dy) / 2 - abs(oy)))
    if pth:
        feats['min_pth_drill'] = min(pth)
    if pth_ann:
        feats['min_pth_annular'] = min(pth_ann)
    for k, val in feats.items():
        if k in limits and val < limits[k] - 1e-6:
            blocking.append(f'{k} {val:.3f} mm under the fab limit {limits[k]} mm')
    rows = [dict(severity=s, type=t, count=n) for (s, t), n in by.most_common()]
    accepted = pcbmodel.load_accepted(cfg, a.board, 'drc')
    if accepted:
        notes.append('accepted.csv rows do not apply to DRC: fix the board or its rules, so the DRC stays a clean zero')
    pcbmodel.write_result(cfg, a.board, 'drc' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, errors=errors, warnings=warnings,
                               unconnected=unconnected, parity=parity, smallest=feats, fab_limits=limits, notes=notes,
                               kicad=subprocess.run(['kicad-cli', 'version'], capture_output=True, text=True).stdout.strip()),
                          drc_inputs)
    print(f"{a.board}: DRC {errors} errors, {warnings} warnings, {unconnected} unconnected, {parity} parity; "
          f"smallest {', '.join(f'{k} {v:.3f}' for k, v in feats.items())}; {'FAIL' if blocking else 'PASS'}")
    for b in blocking + notes:
        print('  ' + b)
    if warnings:
        print('  warnings: ' + ', '.join(f'{t} x{n}' for (s, t), n in by.most_common() if s == 'warning'))
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
