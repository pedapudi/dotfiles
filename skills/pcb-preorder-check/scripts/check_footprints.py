#!/usr/bin/env python3
"""Do the footprints' pads match the part maker's land pattern? Checked on the placed board.

Why: DRC, netlist parity and pin-name checks all passed a hand-drawn LM5146 footprint whose side pads
sat half a pitch off the real package. None of them compares footprint geometry with the part. This
does, against numbers transcribed by hand from the maker's drawing (the outside truth), without fitting
any shift: a fitted shift would absorb part of a pitch error.

Reference table (CSV; see references/config.md):
  footprint  the footprint name (lib:name or name) OR the part's MPN: rows keyed by MPN check whatever
             footprint each part with that MPN uses, which also catches a wrong footprint choice
  pins       '1-8' (numbers stepped by dx, dy), 'S*7' (seven rectangles of pad S), or one pad name
  x, y       first pad centre, mm, footprint frame (KiCad Y down), package centre at 0,0; empty = not given
  dx, dy     step for a range
  w, h       land size (kind land), lead size (lead), box the pad must stay inside (within)
  drill      maker's hole (kind hole); w, h then give the pin section (h empty: round pin)
  kind       land | lead | hole | npth | within | exists | origin
             npth matches a locating hole by position. Drill gives the drawing's minimum PCB hole diameter.
             origin takes x,y, a pad name, or NPTH: where the
             maker's 0,0 lies in the footprint) | rotate (x = degrees to turn the maker's drawing into
             the footprint's frame) | note
  source     document, revision, page, figure
Checks per pad: every reference pad exists and every numbered copper pad is referenced; land: our pad
covers >= 75 % of the maker's land on each axis (a half-pitch shift covers 0 %); lead: pad covers the
lead; hole: centre within 0.05 mm and drill over the pin diagonal by 0.10 mm.

Coverage: every fitted part with two or more numbered copper pads is listed. A part passes with a
datasheet reference, or with JLC's footprint landing every pad on the same pin (orientation.csv
verdict shown/irrelevant from check_orientation.py: a third-party drawing, weaker than the maker's
because it tests pad centres, not pad size). Parts with neither are UNCHECKED and block, unless the
footprint comes from KiCad's own library and --allow-stock is given.
Also reported: one MPN drawn with more than one footprint (the drawings can disagree with each other,
as the mirrored fuse-clip pair did).

usage: python3 check_footprints.py <pcbcheck.json> <board> [--pcb F] [--allow-stock] [--tag T]
"""
import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

POS_TOL, SIZE_TOL, LEAD_TOL, DRILL_TOL, COVER_MIN, HOLE_CLEAR = 0.05, 0.15, 0.02, 0.15, 0.75, 0.10
STOCK = re.compile(r'^(Resistor_SMD|Capacitor_SMD|Capacitor_THT|Inductor_SMD|Diode_SMD|LED_SMD|Package_|Connector_|'
                   r'Crystal|Fuse|TestPoint|MountingHole|Button_Switch_SMD|Jumper)')


def load_reference(path):
    ref = {}
    if not path or not Path(path).exists():
        return ref
    for r in csv.DictReader(open(path, newline='', encoding='utf-8')):
        if not r['footprint'] or r['footprint'].startswith('#'):
            continue
        fp = ref.setdefault(r['footprint'], dict(rows=[], sources=set(), notes=[], origin=None, rotate=0.0))
        fp['sources'].add(r['source'])
        kind = r['kind']
        f = lambda k: float(r[k]) if r.get(k) not in ('', None) else 0.0
        if kind == 'origin':
            fp['origin'] = (r['pins'] or None, f('x'), f('y')); continue
        if kind == 'rotate':
            fp['rotate'] = f('x'); continue
        if kind in ('note', 'missing'):
            fp['notes'].append(r.get('note', '')); continue
        m = re.fullmatch(r'(\d+)-(\d+)', r['pins']); rep = re.fullmatch(r'(\w+)\*(\d+)', r['pins'])
        if m:
            a, b = int(m[1]), int(m[2]); names = [str(n) for n in (range(a, b + 1) if b >= a else range(a, b - 1, -1))]
        elif rep:
            names = [rep[1]] * int(rep[2])
        else:
            names = [r['pins']]
        for i, n in enumerate(names):
            fp['rows'].append(dict(num=n, x=None if r['x'] == '' else f('x') + i * f('dx'), y=None if r['y'] == '' else f('y') + i * f('dy'),
                                   w=f('w'), h=f('h'), drill=f('drill'), kind=kind))
    return ref


def part_rects(part):
    """Footprint-frame rectangles per pad (custom pads: anchor, each primitive's box, and the whole outline)."""
    out = []
    for p in part.pads:
        la = (p.angle - part.rot) % 360          # pad angle within the footprint
        local = la % 180
        w, h = (p.h, p.w) if abs(local - 90) < 1e-6 else (p.w, p.h)
        rects = [(p.lx, p.ly, w, h)]
        if p.shape == 'custom':
            for pr in p.prims:
                if pr[0] == 'poly' and pr[1]:
                    xs, ys = [q[0] for q in pr[1]], [q[1] for q in pr[1]]
                    pw, ph = max(xs) - min(xs), max(ys) - min(ys); cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                    if abs(local - 90) < 1e-6:
                        pw, ph = ph, pw
                    dx, dy = pcbmodel.rot_local_to_board(cx, cy, la) if la else (cx, cy)   # pad frame -> footprint frame
                    rects.append((p.lx + dx, p.ly + dy, pw, ph))
            x0 = min(r[0] - r[2] / 2 for r in rects); x1 = max(r[0] + r[2] / 2 for r in rects)
            y0 = min(r[1] - r[3] / 2 for r in rects); y1 = max(r[1] + r[3] / 2 for r in rects)
            rects.append(((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0))
        for x, y, w2, h2 in rects:
            out.append(dict(num=p.number, kind=p.kind, cu=p.copper, x=x, y=y, w=w2, h=h2, drill=p.drill))
    return out


def compare(pads, ref):
    lines, ok = [], True
    rows = ref['rows']
    rot = ref['rotate']
    if rot:   # turn the maker's drawing into the footprint frame (explicit, never fitted)
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        rows = [dict(r, x=None if r['x'] is None else r['x'] * c + (r['y'] or 0) * s, y=None if r['y'] is None else -(r['x'] or 0) * s + r['y'] * c,
                     w=r['w'] if round(rot / 90) % 2 == 0 else r['h'], h=r['h'] if round(rot / 90) % 2 == 0 else r['w']) for r in rows]
    by = {}
    locating_holes = []
    for p in pads:
        if p['kind'] == 'np_thru_hole':
            locating_holes.append(p)
        elif p['num'] and p['cu']:
            by.setdefault(p['num'], []).append(p)
    shift = (0.0, 0.0)
    if ref['origin']:
        name, ox, oy = ref['origin']
        if name == 'NPTH':
            if not locating_holes:
                return False, 0.0, ['no NPTH holes found for NPTH origin']
            shift = (sum(p['x'] for p in locating_holes) / len(locating_holes), sum(p['y'] for p in locating_holes) / len(locating_holes))
        elif name and name in by:
            shift = (by[name][0]['x'], by[name][0]['y'])
        else:
            shift = (ox, oy)
    dist = lambda p, r: math.hypot(0 if r['x'] is None else p['x'] - r['x'] - shift[0], 0 if r['y'] is None else p['y'] - r['y'] - shift[1])
    worst = 0.0
    for r in rows:
        cands = locating_holes if r['kind'] == 'npth' else by.get(r['num'], [])
        if not cands:
            ok = False; lines.append(f"pad {r['num']}: missing in footprint"); continue
        if r['kind'] == 'exists':
            continue
        p = min(cands, key=lambda p: dist(p, r) + 0.1 * (abs(p['w'] - r['w']) + abs(p['h'] - r['h'])))
        if r['kind'] == 'npth':
            locating_holes.remove(p)
        px, py = p['x'] - shift[0], p['y'] - shift[1]; d = dist(p, r)
        if r['kind'] != 'within':
            worst = max(worst, d)
        msg = []
        axes = [(a, pc, pw, rc, rw) for a, pc, pw, rc, rw in (('x', px, p['w'], r['x'], r['w']), ('y', py, p['h'], r['y'], r['h'])) if rc is not None]
        if r['kind'] == 'land':
            for axis, pc, pw, rc, rw in axes:
                lo, hi = max(pc - pw / 2, rc - rw / 2), min(pc + pw / 2, rc + rw / 2)
                cover = max(0.0, hi - lo) / rw if rw else 1.0
                if cover < COVER_MIN:
                    ok = False; msg.append(f'covers {cover:.0%} of the land in {axis}')
                elif abs(pw - rw) > SIZE_TOL or abs(pc - rc) > POS_TOL:
                    msg.append(f'{axis}: pad {pc - pw / 2:.3f}..{pc + pw / 2:.3f} land {rc - rw / 2:.3f}..{rc + rw / 2:.3f}')
        elif r['kind'] in ('lead', 'within'):
            for axis, pc, pw, rc, rw in axes:
                if not rw:
                    if abs(pc - rc) > POS_TOL:
                        ok = False; msg.append(f'centre off {pc - rc:+.3f} in {axis}')
                    continue
                bad = (pc - pw / 2 > rc - rw / 2 + LEAD_TOL or pc + pw / 2 < rc + rw / 2 - LEAD_TOL) if r['kind'] == 'lead' else \
                      (pc - pw / 2 < rc - rw / 2 - LEAD_TOL or pc + pw / 2 > rc + rw / 2 + LEAD_TOL)
                if bad:
                    ok = False; msg.append(f"{r['kind']} fails in {axis}: pad {pc - pw / 2:.3f}..{pc + pw / 2:.3f} ref {rc - rw / 2:.3f}..{rc + rw / 2:.3f}")
        elif r['kind'] in ('hole', 'npth'):
            if d > POS_TOL:
                ok = False; msg.append(f'hole centre off {d:.3f}')
            dd = p['drill'][0] if p['drill'] else 0.0
            diag = math.hypot(r['w'], r['h']) if r['h'] else r['w']
            need = diag + HOLE_CLEAR if diag else 0.0
            if r['drill']:
                if r['kind'] == 'npth':
                    need = max(need, r['drill'])
                else:
                    need = min(need, r['drill']) if need else r['drill'] - DRILL_TOL
                if abs(dd - r['drill']) > DRILL_TOL:
                    msg.append(f"drill {dd} vs maker {r['drill']}")
            if dd < need - 1e-9:
                ok = False; msg.append(f'drill {dd} under {need:.2f} (pin section {diag:.2f})')
        if msg:
            lines.append(f"pad {r['num']} at ({p['x']:.3f},{p['y']:.3f}): " + '; '.join(msg))
    extra = sorted(set(by) - {r['num'] for r in rows})
    if extra:
        ok = False; lines.append('footprint pads not in the reference: ' + ', '.join(extra))
    return ok, worst, lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--pcb'); ap.add_argument('--allow-stock', action='store_true')
    ap.add_argument('--tag', default='')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config); board = cfg.load(a.board, a.pcb)
    refpath = cfg.table('footprint_reference'); refs = load_reference(refpath)
    ori, op_used = {}, None
    op = cfg.out / a.board / 'orientation.csv'
    oj = cfg.out / a.board / 'orientation.json'
    if op.exists():
        try:
            result = json.loads(oj.read_text())
            same_board = result.get('inputs', {}).get('pcb', {}).get('sha256') == pcbmodel.sha256(board.path)
            same_csv = result.get('csv_sha256') == pcbmodel.sha256(op)
            current = all(Path(v['path']).exists() and pcbmodel.sha256(v['path']) == v['sha256']
                          for v in result.get('inputs', {}).values())
            if same_board and same_csv and current:
                with op.open(newline='', encoding='utf-8') as f:
                    ori = {r['ref']: r['verdict'] for r in csv.DictReader(f)}
                op_used = op
        except (OSError, ValueError, KeyError):
            pass
    rows, blocking = [], []
    by_mpn = {}
    for part in sorted(board.parts.values(), key=lambda p: p.ref):
        numbered = {p.number for p in part.pads if p.copper and p.number}
        ref = refs.get(part.mpn) or refs.get(part.fpid) or refs.get(part.fpname)
        if not part.fitted or (len(numbered) < 2 and not (ref and ref['rows'])):
            continue
        if part.mpn:
            by_mpn.setdefault(part.mpn, set()).add(part.fpid)
        key = part.mpn if part.mpn in refs else (part.fpid if part.fpid in refs else part.fpname)
        row = dict(ref=part.ref, mpn=part.mpn, footprint=part.fpid, assembled=int(part.assembled), method='', result='', worst_mm='', detail='', source='')
        if ref and ref['rows']:
            ok, worst, lines = compare(part_rects(part), ref)
            row.update(method=f'datasheet ({key})', result='pass' if ok else 'FAIL', worst_mm=f'{worst:.3f}',
                       detail=' | '.join(lines), source=' ; '.join(sorted(ref['sources'])))
        elif ori.get(part.ref) in ('shown', 'irrelevant'):
            row.update(method='JLC footprint overlay', result='pass', detail=f"orientation.csv {ori[part.ref]}")
        elif STOCK.match(part.fpid) and a.allow_stock:
            row.update(method='KiCad stock footprint (not compared)', result='accepted')
        else:
            row.update(method='none', result='UNCHECKED', detail='no maker reference rows and no JLC overlay')
        rows.append(row)
        if row['result'] in ('FAIL', 'UNCHECKED'):
            blocking.append(f"{part.ref} {part.mpn} {part.fpid}: {row['result']} {row['detail'][:300]}")
    multi = {m: sorted(f) for m, f in by_mpn.items() if len(f) > 1}
    notes = [f'{m} is drawn with {len(f)} footprints: {", ".join(f)}' for m, f in sorted(multi.items())]
    from collections import Counter
    counts = dict(Counter(r['result'] for r in rows))
    inputs = {'pcb': a.pcb or cfg.p(cfg.boards[a.board]['pcb']), 'footprint_reference': refpath}
    if op_used is not None and any(r['method'] == 'JLC footprint overlay' for r in rows):
        inputs['orientation'] = op_used
        inputs['orientation_json'] = oj
    pcbmodel.write_result(cfg, a.board, 'footprints' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts, review=notes),
                          inputs)
    print(f"{a.board}: {len(rows)} checked fitted parts {counts}; {'FAIL' if blocking else 'PASS'}")
    for b in blocking:
        print('  ' + b)
    for n in notes:
        print('  REVIEW ' + n)
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
