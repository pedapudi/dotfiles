#!/usr/bin/env python3
"""Write a board's assembly BOM and CPL (JLCPCB column names) into a staging folder.

The files go to <out>/<board>/staging/, never to a place you upload from. gate.py copies them to
<out>/<board>/release/ only when every required check has passed on these exact files. That is
the point of the staging step: a check's result has to block the export, not sit beside it.

Placement rule (what JLC does with the CPL): JLC puts the origin of its own EasyEDA footprint for
the LCSC number at (Mid X, Mid Y) and turns it counter-clockwise by Rotation, viewed from the top,
Y up. KiCad's footprint origin and zero angle are not JLC's, so each part type may need:
  offset_deg  added to KiCad's rotation,
  dx_mm,dy_mm JLC's footprint origin in the KiCad footprint's own frame (mm, Y down),
from an offsets table (CSV: key,offset_deg,dx_mm,dy_mm[,...]); key is looked up as the reference,
then the LCSC number, then the MPN, then the footprint (lib:name or name). A missing row means 0.
The offsets table is a proposal, not evidence: check_orientation.py judges every row.

Coordinates: Mid X = x, Mid Y = -y (KiCad's absolute frame, which is the frame of Gerbers that
kicad-cli exports without --use-drill-file-origin). Bottom side: Rotation = (180 - KiCad + offset).

usage: python3 export_jlc.py <pcbcheck.json> <board> [--offsets file.csv] [--gerbers] [--pcb F] [--to DIR]
  --offsets defaults to the board's "offsets" entry in the config.
  --gerbers also runs kicad-cli to export Gerbers and drills into staging/gerbers (needs KiCad 9).
"""
import argparse
import csv
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402


def offsets_for(path):
    if not path or not Path(path).exists():
        return {}
    return {r['key']: r for r in csv.DictReader(open(path, newline='', encoding='utf-8'))}


def lookup(table, part):
    for k in (part.ref, part.lcsc, part.mpn, part.fpid, part.fpname):
        if k and k in table:
            return table[k], k
    return {}, ''


def cpl_rows(board, table):
    rows, used = [], {}
    for part in sorted(board.parts.values(), key=lambda p: p.ref):
        if not part.assembled:
            continue
        r, key = lookup(table, part)
        dx, dy = float(r.get('dx_mm') or 0), float(r.get('dy_mm') or 0)
        a = math.radians(part.rot)
        x = part.x + dx * math.cos(a) + dy * math.sin(a)
        y = part.y - dx * math.sin(a) + dy * math.cos(a)
        rot = ((180 - part.rot) if part.side == 'bottom' else part.rot) + float(r.get('offset_deg') or 0)
        rows.append([part.ref, f'{x:.4f}mm', f'{-y:.4f}mm', 'Bottom' if part.side == 'bottom' else 'Top', f'{rot % 360:.3f}'])
        used[part.ref] = key
    return rows, used


def bom_rows(board):
    groups = {}
    for part in board.parts.values():
        if part.assembled:
            value = part.overlay.get('value') or part.value
            groups.setdefault((value, part.fpid, part.mpn, part.lcsc), []).append(part.ref)
    return [[v, ','.join(sorted(refs)), fp, lcsc, mpn, len(refs)] for (v, fp, mpn, lcsc), refs in sorted(groups.items())]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--offsets'); ap.add_argument('--gerbers', action='store_true')
    ap.add_argument('--pcb', help='read this board file instead of the configured one (for fault replays)')
    ap.add_argument('--to', help='write here instead of <out>/<board>/staging (fault replays)')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config)
    source = Path(a.pcb or cfg.p(cfg.boards[a.board]['pcb'])).resolve()
    source_hash = pcbmodel.sha256(source)
    board = cfg.load(a.board, source)
    table = offsets_for(a.offsets or cfg.board_paths(a.board).get('offsets'))
    destination = Path(a.to) if a.to else cfg.out / a.board / 'staging'
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f'.{destination.name}-', dir=destination.parent))
    cpl, used = cpl_rows(board, table)
    with open(stage / f'{a.board}-cpl.csv', 'w', newline='') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation']); w.writerows(cpl)
    with open(stage / f'{a.board}-bom.csv', 'w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #', 'Manufacturer Part #', 'Quantity']); w.writerows(bom_rows(board))
    no_row = sorted(r for r, k in used.items() if not k)
    gerber_hashes = {}
    if a.gerbers:
        g = stage / 'gerbers'; g.mkdir(exist_ok=True)
        layers = ','.join(board.copper_layers + ['F.Paste', 'B.Paste', 'F.Silkscreen', 'B.Silkscreen', 'F.Mask', 'B.Mask', 'Edge.Cuts'])
        subprocess.run(['kicad-cli', 'pcb', 'export', 'gerbers', '--layers', layers, '--subtract-soldermask', '--no-protel-ext',
                        '-o', str(g) + '/', str(board.path)], check=True, capture_output=True)
        subprocess.run(['kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-units', 'mm',
                        '--excellon-separate-th', '-o', str(g) + '/', str(board.path)], check=True, capture_output=True)
        gerber_hashes = {str(p.relative_to(stage)): pcbmodel.sha256(p) for p in sorted(g.rglob('*')) if p.is_file()}
    # Record hashes of the board and staged outputs so gate.py refuses stale Gerbers, BOM or CPL.
    staged = {
        f'{a.board}-cpl.csv': pcbmodel.sha256(stage / f'{a.board}-cpl.csv'),
        f'{a.board}-bom.csv': pcbmodel.sha256(stage / f'{a.board}-bom.csv'),
        **gerber_hashes,
    }
    if pcbmodel.sha256(source) != source_hash:
        sys.exit('board changed during export; rerun export_jlc.py')
    (stage / 'export.json').write_text(json.dumps(dict(
        board=a.board,
        pcb=dict(path=str(source), sha256=source_hash),
        gerbers_exported=bool(a.gerbers),
        files=staged,
    ), indent=1))
    if destination.exists():
        archive = Path(tempfile.mkdtemp(prefix=f'.{destination.name}-previous-', dir=destination.parent))
        destination.rename(archive / destination.name)
    stage.rename(destination)
    print(f'{destination}: {len(cpl)} placements; {len(no_row)} without an offsets row (taken as 0, judged by check_orientation.py)')
    if a.gerbers:
        print(f'{destination / "gerbers"}: Gerbers and drills (absolute coordinates)')


if __name__ == '__main__':
    main()
