#!/usr/bin/env python3
"""Connector polarity against the part's own moulded marks, and every mating pair across boards.

Why: a 12 V XT30 umbilical was wired against the moulded +/- marks on both of its ends, on purpose, so
that a straight lead "still works". The result was two identical outlets side by side with opposite
polarity, and any standard XT30 lead or bench supply would reverse the 12 V rail. A mating check
alone passes such a design (both ends are wrong the same way). The outside truth is the physical
part: which contact the maker marks + (or pin 1), at which position in its drawing.

Three checks over every board in the config:
1. Marks (connector-marks table: part,x,y,mark,source): `part` is an MPN or footprint name; x,y is the
   marked contact's centre in the footprint frame (KiCad, Y down) as drawn in the maker's orientation;
   mark is '+', '-', 'peg' (a locating feature that must be there: it pins the frame), or 'pin:N'
   (the maker's pin N must be our pad N). '+' must carry a supply net, '-' a ground net.
2. Same part, same contact: every instance of one connector MPN, on any board and any footprint whose
   pads sit at the same positions, must not put ground on a contact that another instance uses for a
   supply. This needs no marks table and catches the umbilical fault on its own.
3. Mates (mates table: board_a,ref_a,board_b,ref_b,map,expect,note): map 'marks' pairs contacts by mark,
   'pads' pairs pad n with pad n, or explicit 'a=b;...'; ground must meet ground and supply meet a
   supply of similar voltage on the other end. board_b 'external' checks side A against `expect`
   ('+=pwr;-=gnd;3=sig'), for a mate that is a bought cable or device (a motor's port).
Roles come from each board's nets table (ground = 0..0 V; class power, or a positive range on a supply-
named net) and fall back to net names.

What it cannot see: a marks row transcribed wrong (cite the drawing and confirm on the part in hand
before soldering a hand-fit connector), a cable that is not wired as `map` says, signal swaps between
two non-power pins unless the mate lists them.

usage: python3 check_connectors.py <pcbcheck.json> [--pcb board=F ...] [--tag T]
"""
import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

LOC = 0.3   # mm: a mark locates the pad whose centre is this close
GND_NAME = re.compile(r'(^|[_/])(A|P|D|PWR_|LOGIC_|SIG_)?GND\d*$|^GND|^VSS|^0V$', re.I)
PWR_NAME = re.compile(r'^\+|^V(BUS|BAT|CC|DD|IN|SYS|MOT)|VBUS|VBAT|^\d+V\d*|_\d+V\d*($|_)|^\+?\d+V', re.I)


def role(board, net):
    if not net or net.startswith('unconnected-'):
        return ''
    r = board.nets_csv.get(net)
    if r:
        try:
            lo, hi = float(r.get('normal_min_v') or 'nan'), float(r.get('normal_max_v') or 'nan')
        except ValueError:
            lo = hi = float('nan')
        if lo == 0 and hi == 0:
            return 'gnd'
        if (r.get('class') or '').lower() == 'power' or (hi == hi and hi > 2.5 and PWR_NAME.search(net)):
            return 'pwr'
    if GND_NAME.search(net):
        return 'gnd'
    if PWR_NAME.search(net):
        return 'pwr'
    return 'sig'


def mate_voltage(a, b):
    if a is None or b is None:
        return 'FAIL', 'unproven: one or both sides missing normal voltage range in nets.csv'
    for idx, label in ((2, 'minimum'), (3, 'maximum')):
        fa, fb = a[idx], b[idx]
        if fa is None or fb is None:
            return 'FAIL', f'unproven: one or both sides missing fault_{"min" if idx == 2 else "max"}_v in nets.csv'
        if abs(fa - fb) > 0.15 * max(abs(fa), abs(fb)):
            return 'FAIL', f'fault {label} {fa:g} V on one side, {fb:g} V on the other'
    for idx, label in ((0, 'minimum'), (1, 'maximum')):
        va, vb = a[idx], b[idx]
        if abs(va - vb) > 0.15 * max(abs(va), abs(vb)):
            return 'REVIEW', f'nets tables disagree: normal {label} {va:g} V vs {vb:g} V on one wire'
    return 'PASS', ''


def is_connector(part, marked):
    return part.mpn in marked or part.fpid in marked or part.fpname in marked or \
        bool(re.match(r'(J|P|CN|X|CON)[_\dA-Z]', part.ref)) or 'conn' in part.fpid.lower()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('--pcb', action='append', default=[]); ap.add_argument('--tag', default='')
    ap.add_argument('--boards', help='comma-separated subset of the config boards')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config)
    over = dict(x.split('=', 1) for x in a.pcb)
    names = a.boards.split(',') if a.boards else list(cfg.boards)
    boards = {n: cfg.load(n, over.get(n)) for n in names}
    marks = defaultdict(list)
    mp = cfg.table('connector_marks')
    if mp and mp.exists():
        for r in csv.DictReader(open(mp, newline='', encoding='utf-8')):
            if r['part'] and not r['part'].startswith('#'):
                marks[r['part']].append(r)
    rows, extra, review = [], [], []
    contacts = {}   # (board, ref) -> {mark: (pad, net, role)}

    # 1. marks
    for bn, b in boards.items():
        for part in sorted(b.parts.values(), key=lambda p: p.ref):
            rs = marks.get(part.mpn) or marks.get(part.fpid) or marks.get(part.fpname)
            if not rs or not part.fitted:
                continue
            got = {}
            for r in rs:
                x, y = float(r['x']), float(r['y'])
                near = sorted(part.pads, key=lambda q: (q.lx - x) ** 2 + (q.ly - y) ** 2)
                q = near[0] if near and ((near[0].lx - x) ** 2 + (near[0].ly - y) ** 2) ** 0.5 <= LOC else None
                m = r['mark'].strip()
                res, why = 'PASS', ''
                if q is None:
                    res, why = 'FAIL', f'no pad at the marked position ({x:g},{y:g}): footprint not drawn in the maker\'s frame'
                elif m in ('+', '-'):
                    ro = role(b, q.net)
                    want = 'pwr' if m == '+' else 'gnd'
                    if ro != want:
                        res = 'FAIL' if ro in ('pwr', 'gnd') or not ro else 'REVIEW'
                        why = f"contact marked {m} carries {q.net or 'no net'} ({ro or 'unconnected'})"
                    got[m] = (q.number, q.net, ro)
                elif m.startswith('pin:'):
                    if q.number != m[4:]:
                        res, why = 'FAIL', f'maker pin {m[4:]} is our pad {q.number}'
                    got[m] = (q.number, q.net, role(b, q.net))
                rows.append(dict(check='marks', board=bn, ref=part.ref, mpn=part.mpn, footprint=part.fpid, contact=m,
                                 pad=q.number if q else '', net=q.net if q else '', result=res, detail=why, source=r.get('source', '')[:200]))
            contacts[(bn, part.ref)] = got

    # 2. same part, same contact
    groups = defaultdict(list)
    marked = set(marks)
    for bn, b in boards.items():
        for part in b.parts.values():
            if part.fitted and part.mpn and is_connector(part, marked):
                groups[part.mpn].append((bn, b, part))
    for mpn, inst in sorted(groups.items()):
        if len(inst) < 2:
            continue
        shapes = defaultdict(list)
        for bn, b, part in inst:
            key = tuple(sorted((round(q.lx, 1), round(q.ly, 1)) for q in part.pads if q.copper and q.number))
            shapes[key].append((bn, b, part))
        if len(shapes) > 1:
            review.append(f'{mpn}: {len(shapes)} different pad layouts ({", ".join(sorted({p.fpid for _, _, p in inst}))}); contacts compared within each layout only')
        for key, same in shapes.items():
            # only instances that carry power (a supply and a ground contact): a generic header used for
            # ground+signal in one place and supply+ground in another is not a polarity conflict
            same = [(bn, b, part) for bn, b, part in same
                    if {role(b, q.net) for q in part.pads if q.copper} >= {'pwr', 'gnd'}]
            by_pos = defaultdict(set)
            for bn, b, part in same:
                for q in part.pads:
                    if q.copper and q.number:
                        ro = role(b, q.net)
                        if ro in ('pwr', 'gnd'):
                            by_pos[(round(q.lx, 1), round(q.ly, 1))].add((ro, f'{bn}:{part.ref}.{q.number}={q.net}'))
            for pos, seen in sorted(by_pos.items()):
                if {r for r, _ in seen} == {'pwr', 'gnd'}:
                    gnd = [w for r, w in seen if r == 'gnd']; pwr = [w for r, w in seen if r == 'pwr']
                    why = f'contact at {pos}: ground on {", ".join(sorted(gnd))}; supply on {", ".join(sorted(pwr))}'
                    rows.append(dict(check='same part', board='*', ref='', mpn=mpn, footprint='/'.join(sorted({p.fpid for _, _, p in same})),
                                     contact=str(pos), pad='', net='', result='FAIL', detail=why, source=''))
            if len({p.fpid for _, _, p in same}) > 1:
                review.append(f'{mpn}: one pad layout drawn as {len({p.fpid for _, _, p in same})} footprints '
                              f'({", ".join(sorted({p.fpid for _, _, p in same}))}): keep one footprint per physical part')

    # 3. mates
    mt = cfg.table('mates')
    if mt and mt.exists():
        for m in csv.DictReader(open(mt, newline='', encoding='utf-8')):
            ba, ra, bb, rb, how = m['board_a'], m['ref_a'], m['board_b'], m['ref_b'], (m.get('map') or 'marks').strip()
            missing_b = [x for x in (ba, bb) if x != 'external' and x not in cfg.boards]
            if missing_b:
                extra.append(f'mate {ba}:{ra} <-> {bb}:{rb}: unknown board(s) {", ".join(missing_b)} not in config')
                continue
            if ba not in boards or (bb != 'external' and bb not in boards):
                continue
            A = boards[ba].parts.get(ra)
            if A is None:
                extra.append(f'mate {ba}:{ra}: no such part'); continue
            def side(bn, part):
                if how == 'marks':
                    return {k: v for k, v in contacts.get((bn, part.ref), {}).items()}
                return {q.number: (q.number, q.net, role(boards[bn], q.net)) for q in part.pads if q.copper and q.number}
            ca = side(ba, A)
            if bb == 'external':
                for item in [x for x in (m.get('expect') or '').split(';') if '=' in x]:
                    k, want = [s.strip() for s in item.split('=', 1)]
                    got = ca.get(k)
                    res = 'PASS' if got and got[2] == want else 'FAIL'
                    why = f"{k}: expected {want}, board has {got[1] if got else 'nothing'} ({got[2] if got else ''})"
                    rows.append(dict(check='mate', board=ba, ref=ra, mpn=A.mpn, footprint=A.fpid, contact=k, pad=got[0] if got else '',
                                     net=got[1] if got else '', result=res, detail=f'external {rb}: {why}', source=m.get('note', '')))
                continue
            B = boards[bb].parts.get(rb)
            if B is None:
                extra.append(f'mate {bb}:{rb}: no such part'); continue
            cb = side(bb, B)
            pairs = [tuple(x.split('=', 1)) for x in how.split(';')] if '=' in how else [(k, k) for k in sorted(set(ca) | set(cb))]
            if how == 'marks' and (not ca or not cb):
                missing_m = [f'{bn}:{pt.ref} ({pt.mpn})' for bn, pt, cs in ((ba, A, ca), (bb, B, cb)) if not cs]
                extra.append(f'mate {ba}:{ra} <-> {bb}:{rb}: no marks for {", ".join(missing_m)}; cannot pair contacts by the physical part')
            for ka, kb in pairs:
                x, y = ca.get(ka), cb.get(kb)
                ra_, rb_ = (x[2] if x else ''), (y[2] if y else '')
                res, why = 'PASS', ''
                if x is None or y is None:
                    res, why = 'FAIL', 'mapped contact missing on one or both parts'
                elif {ra_, rb_} == {'pwr', 'gnd'}:
                    res, why = 'FAIL', 'ground meets supply'
                elif ra_ != rb_ and (ra_ and rb_):
                    res, why = 'REVIEW', f'{ra_} meets {rb_}'
                elif bool(ra_) != bool(rb_):
                    res, why = 'REVIEW', 'connected on one side only'
                elif ra_ == 'pwr':
                    sa = pcbmodel.voltage_range(boards[ba].nets_csv.get(x[1]))
                    sb = pcbmodel.voltage_range(boards[bb].nets_csv.get(y[1]))
                    res, why = mate_voltage(sa, sb)
                detail = f"{ka}: {x[1] if x else '-'} ({ra_ or 'open'}) <-> {kb}: {y[1] if y else '-'} ({rb_ or 'open'}) {why}".strip()
                rows.append(dict(check='mate', board=ba, ref=f'{ra}<->{bb}:{rb}', mpn=A.mpn, footprint=A.fpid, contact=f'{ka}={kb}',
                                 pad='', net='', result=res, detail=detail, source=m.get('note', '')))
    accepted = pcbmodel.load_accepted(cfg, '_system', 'connectors')
    for r in rows:
        item = f"{r['board']}:{r['ref']}:{r['contact']}"
        if r['result'] == 'FAIL' and item in accepted:
            r['result'], r['detail'] = 'accepted', f"{r['detail']}; judged: {accepted[item]}"
    blocking = extra + [f"{r['check']} {r['board']}:{r['ref']} {r['mpn']} [{r['contact']}]: {r['detail']}" for r in rows if r['result'] == 'FAIL']
    counts = dict(Counter(r['result'] for r in rows))
    inputs = {f'pcb:{n}': b.path for n, b in boards.items()}
    inputs.update(marks=mp, mates=mt)
    pcbmodel.write_result(cfg, '_system', 'connectors' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts, review=review, boards=names), inputs)
    print(f"connectors over {', '.join(names)}: {len(rows)} rows {counts}; {'FAIL' if blocking else 'PASS'}")
    for x in blocking:
        print('  ' + x)
    for x in review:
        print('  REVIEW ' + x)
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
