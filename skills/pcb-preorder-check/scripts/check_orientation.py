#!/usr/bin/env python3
"""Will the assembler place every part on the right pads, the right way round? Proven from the order files.

What it compares against (the outside truth): JLC's own EasyEDA footprint and symbol for the LCSC
number in the order BOM, placed where the order CPL tells JLC to place it. JLC places by that
footprint, not by ours, so this is the placement that will be built.

For every CPL row it asks:
1. Pads: does every JLC pad centre land on our copper (real pad shape) of the same pin? Polarity
   terms (anode/cathode, +/-) must agree by function; other pins by pad number or function letter.
   A JLC pin labelled only by a number names no function and is judged by copper alone.
2. Orientation: is there another turn (90/180/270 about the pad centre) that JLC's pads would accept
   just as well? Pads cannot tell such turns apart (two identical pads, a square grid), so the
   placement is proven only by something the turn would change:
     - pin labels: the turn swaps pads whose JLC functions differ (question 1 then decides);
     - body: JLC's package outline moves by d >= 0.3 mm under the turn and its centre sits within d/3
       of our F.Fab outline centre (beyond 2d/3 the part is turned: BODY TURNED);
     - mark: JLC's "+" pad lands on our +/anode pad (else MARK WRONG);
     - or the turn changes nothing that matters (same functions swapped, body does not move).
   Otherwise NOT SHOWN.
3. Frame: the CPL point must sit on the footprint (a constant offset over all parts is a frame error
   such as Y written as H - y). With --gerber-edge the frame is also read from the Edge.Cuts Gerber.
4. Consistency: every assembled part has one CPL row and one BOM line; nothing else is placed.

Verdicts shown / irrelevant / manual pass; everything else blocks (gate.py). A person's judgement for a
part the check cannot decide (no JLC record, assembly-only footprints, drawing-only differences) goes
in the manual CSV (board,ref,cpl_rot,evidence) for that exact rotation; a rotation change voids it.

What it cannot see: a wrong F.Fab outline (our statement of the real body) passes a wrong placement as
the pad test once did; bottom-side parts are not modelled (NOT SHOWN); JLC's line may still correct
or err at its own DFM review. Take JLC's "Confirm Parts Placement" option on every order.

usage: python3 check_orientation.py <pcbcheck.json> <board> [--cpl F] [--bom F] [--pcb F] [--gerber-edge F]
                                     [--fetch] [--suggest]
  CPL/BOM default to the staging files export_jlc.py writes. --fetch fills missing EasyEDA records
  into the cache (public read-only API, paced). --suggest prints offsets rows from JLC's pad fit for
  failing parts: a proposal to try, then rerun this check.
JLC data: JLCEDA/EasyEDA Official Library, read with the vendored jlcfootprint (Bouni/kicad-jlcpcb-tools, MIT).
"""
import argparse
import csv
import json
import math
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'vendor')]
import pcbmodel  # noqa: E402
from jlcfootprint import easyeda_parse as ep  # noqa: E402
from jlcfootprint.geometry import easyeda_pads_to_mm, Pad as JPad  # noqa: E402
from jlcfootprint.drawing import drawing_marks  # noqa: E402

TOL = 0.05        # mm: turned pads coincide
BODY_MOVE = 0.3   # mm: a body that moves less than this under a turn cannot tell the turn apart
FRAME_MM = 1.0    # median CPL-to-footprint distance above this is a frame error, not a part error
PASS = ('shown', 'irrelevant', 'manual')


# --- EasyEDA cache -----------------------------------------------------------------
def fetch(cache, codes, path):
    """Fill cache entries (batch lookup, then footprint and symbol documents). Read-only public API."""
    import urllib.request
    def get(url, body=None):
        req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                     headers={'User-Agent': 'pcb-preorder-check', 'Content-Type': 'application/json'})
        return json.loads(urllib.request.urlopen(req, timeout=30).read())
    todo = sorted(c for c in codes if c not in cache)
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]
        res = ep.parse_devices_response(get('https://pro.easyeda.com/api/devices/searchByCodes',
                                            {'codes': chunk, 'path': '0819f05c4eef4c71ace90d822a990e87'}), chunk)
        for c in chunk:
            h = res.hits.get(c)
            cache[c] = {'hit': None if h is None else dict(h.__dict__)}
    for c in sorted(codes):
        h = cache.get(c, {}).get('hit')
        if not h:
            continue
        for kind, uuid in (('fp', h['puuid']), ('sym', h['symbol_uuid'])):
            if uuid and kind not in cache[c]:
                try:
                    cache[c][kind] = get(f'https://pro.easyeda.com/api/components/{uuid}')
                except Exception as e:  # noqa: BLE001
                    cache[c][kind] = {'error': str(e)}
                time.sleep(0.5)
    Path(path).write_text(json.dumps(cache))


def record(cache, lcsc):
    c = cache.get(lcsc) or {}
    h = c.get('hit')
    if not h or not c.get('fp') or 'error' in c['fp']:
        return None
    rec = ep.assemble_record(lcsc, ep.DeviceHit(**h), ep.parse_puuid_response(c['fp'], h['puuid']),
                             ep.parse_symbol_response(c['sym'], h['symbol_uuid']) if c.get('sym') and 'error' not in c['sym'] else None)
    return rec if rec.pads else None


# --- geometry -----------------------------------------------------------------------
def turn(u, v, cu, cv, deg):
    a = math.radians(deg); du, dv = u - cu, v - cv
    return cu + du * math.cos(a) - dv * math.sin(a), cv + du * math.sin(a) + dv * math.cos(a)


def extent(p, deg=0):
    w, h = p['w'], p['h']
    if round(((p['rot'] + deg) % 180) / 90) % 2:
        w, h = h, w
    return w, h


def symmetries(pads):
    """{turn: {i: j}} for each turn (90/180/270 about the pad-extent centre) that maps the pad set onto itself."""
    if not pads:
        return {}, (0.0, 0.0)
    cu = (min(p['u'] for p in pads) + max(p['u'] for p in pads)) / 2
    cv = (min(p['v'] for p in pads) + max(p['v'] for p in pads)) / 2
    found = {}
    for deg in (90, 180, 270):
        m = {}
        for i, p in enumerate(pads):
            u, v = turn(p['u'], p['v'], cu, cv, deg); w, h = extent(p, deg)
            j = next((j for j, q in enumerate(pads) if abs(q['u'] - u) < TOL and abs(q['v'] - v) < TOL
                      and q['shape'] == p['shape'] and abs(extent(q)[0] - w) < TOL and abs(extent(q)[1] - h) < TOL), None)
            if j is None:
                break
            m[i] = j
        else:
            found[deg] = m
    return found, (cu, cv)


_TRANSISTOR_PIN = {
    'G': 'G', 'GATE': 'G', 'S': 'S', 'SOURCE': 'S', 'D': 'D', 'DRAIN': 'D',
    'B': 'B', 'BASE': 'B', 'E': 'E', 'EMITTER': 'E', 'COLLECTOR': 'C',
}
_POLARISED_FP = re.compile(r'CP_|LED_|Diode|D_SOD|D_SMA|D_SMB|D_SMC|SOD-|Conn|XT30|JST|USB|Header|Fuse_Clip', re.I)


def fn(text):
    """Canonical pin function token: A (anode/+), K (cathode/-), G/S/D/B/E/C for bare transistor terminals,
    or the full normalised name (preserving +/- and digits, e.g. D+, D-, S+, S-, IN+, IN-, VIN, VOUT).
    Purely numeric or placeholder labels ('1', '2', '~') return ''."""
    raw = (text or '').strip().upper()
    if not raw or raw == '~' or re.fullmatch(r'\d+', raw):
        return ''
    tok = re.sub(r'[\s_]', '', raw).replace('−', '-')
    if tok in ('+', 'ANODE', 'POS', 'POSITIVE', 'A'):
        return 'A'
    if tok in ('-', 'CATHODE', 'KATHODE', 'NEG', 'NEGATIVE', 'K'):
        return 'K'
    # Match bare transistor terminal words only (not D+/D-, S+/S-, G1/G2, etc.).
    if tok in _TRANSISTOR_PIN:
        return _TRANSISTOR_PIN[tok]
    return '' if re.fullmatch(r'[~?]*|\d+', tok) else tok


def unpolarised_terminals(part, vendor_pads, package_name):
    if len(vendor_pads) != 2:
        return False
    copper = [q for q in part.pads if q.copper and q.number]
    terminals = {fn(p['ours']) for p in vendor_pads}
    vendor_labels = {fn(p['jlc']) for p in vendor_pads}
    generic = lambda labels: all(not x or re.fullmatch(r'PIN\d+', x) for x in labels)
    if not generic(vendor_labels):
        return False
    if len({q.number for q in copper}) == 2 and terminals == {'A1', 'A2'}:
        # EasyEDA identifies the bidirectional TVS package with a BI suffix.
        return package_name.upper().endswith('-BI')
    if not re.match(r'^(R|C|L|FB|F)(?=[_\d]|$)', part.ref, re.I) or _POLARISED_FP.search(part.fpid):
        return False
    if not generic(terminals):
        return False
    if len({q.number for q in copper}) == 2:
        return all(generic([fn(q.pinfunction)]) for q in copper)
    # A strip resistor can use a four-land Kelvin footprint. In that case the
    # vendor terminals must share the strip ends with the board's sense lands.
    return (len({q.number for q in copper}) == 4 and part.ref.startswith('R')
            and 'kelvin' in part.fpid.lower()
            and all(fn(q.pinfunction) in ('', 'SENSE') for q in copper))


def label_matches(jlc, ours):
    b = fn(ours)
    if not b:
        return False
    aliases = {fn(x) for x in re.split(r'[/|]', jlc or '')} - {''}
    return b in aliases or (b == 'K' and aliases == {'C'})


def same_pin(number, jlc, hit_numbers, ours):
    a, b = fn(jlc), fn(ours)
    if a in ('A', 'K') and b in ('A', 'K'):
        return a == b
    return number in hit_numbers or label_matches(jlc, ours)


# --- judging ------------------------------------------------------------------------
def judge(board, part, rec, X, Y, rot, ox, oy):
    """X, Y: CPL point (Gerber frame, Y up); rot: CPL rotation. Returns (verdict, evidence)."""
    a = math.radians(rot)
    def place(u, v):   # vendor frame (Y up) -> board (KiCad, Y down)
        gx, gy = X + u * math.cos(a) - v * math.sin(a), Y + u * math.sin(a) + v * math.cos(a)
        return gx - ox, -(gy - oy)
    label = {q.number: q.label for q in rec.symbol_pins}
    pads, bad, unnamed_mismatch = [], [], []
    part_names = {q.pinfunction for q in part.pads if q.copper}
    for p in easyeda_pads_to_mm(rec.pads):
        u, v = p.x, -p.y
        bx, by = place(u, v)
        hit = part.pads_at(bx, by)
        ours = hit[0].pinfunction if hit else ''
        numbered_match = False
        if not hit:
            other = [f'{q.ref}.{h.number}' for q in board.parts.values() if q is not part
                     and abs(q.x - bx) < 30 and abs(q.y - by) < 30 for h in q.pads_at(bx, by)]
            bad.append(f"JLC {p.number}({label.get(p.number, '')})->{'other part ' + '/'.join(other) if other else 'no copper'}")
        else:
            jlc = label.get(p.number, '')
            numbers = [h.number for h in hit]
            numbered_match = p.number in numbers
            description = f"JLC {p.number}({jlc})->{'/'.join(numbers)}({ours})"
            matches_other = any(label_matches(jlc, name) for name in part_names)
            # Equivalent channels in a multi-FET package can be named in a
            # different order. With pad numbers fixed, compare their terminal roles.
            jlc_terminal = re.fullmatch(r'([GDSBEC])\d+', fn(jlc))
            ours_terminal = re.fullmatch(r'([GDSBEC])\d+', fn(ours))
            indexed_transistor = part.ref.startswith('Q') and jlc_terminal and ours_terminal
            same_terminal = bool(indexed_transistor and p.number in numbers and jlc_terminal[1] == ours_terminal[1])
            if indexed_transistor and not same_terminal:
                bad.append(description)
            elif matches_other and not same_terminal and not any(label_matches(jlc, h.pinfunction) for h in hit):
                bad.append(description)
            elif not same_pin(p.number, jlc, numbers, ours):
                if fn(jlc) and not re.fullmatch(r'PIN\d+', fn(jlc)):
                    bad.append(description)
                elif not (fn(ours) in ('MOUNT', 'MP') and any(h.number == 'MP' for h in hit)):
                    expected = [q.pinfunction for q in part.pads if q.copper and q.number == p.number]
                    if not fn(ours) or not any(fn(name) == fn(ours) for name in expected):
                        unnamed_mismatch.append(description)
        pads.append(dict(n=p.number, u=u, v=v, w=p.width, h=p.height, rot=p.rotation, shape=p.shape,
                         jlc=label.get(p.number, ''), ours=ours, numbered_match=numbered_match))
    if bad:
        return 'PADS WRONG', '; '.join(bad)
    sym, (cu, cv) = symmetries(pads)
    if not sym:
        if unnamed_mismatch:
            return 'PADS WRONG', '; '.join(unnamed_mismatch)
        return 'shown', 'pads fit one way only'
    try:
        marks = drawing_marks(rec.symbol_shapes, rec.footprint_shapes, rec.footprint_origin)
        plus = marks.positive_pad or marks.positive_pin
        bb = marks.body_box
    except Exception:  # noqa: BLE001
        plus, bb = None, None
    body = None if not bb else ((bb[0] + bb[2]) / 2, -(bb[1] + bb[3]) / 2)   # vendor frame, Y up
    ours_c = part.fab_centre_board()
    directional_shunt = ((part.ref.startswith('R') or 'shunt' in part.fpid.lower())
                         and {'I+', 'I-'} <= {fn(name) for name in part_names})
    unpolarised = unpolarised_terminals(part, pads, rec.package_name)
    why = []
    for deg, m in sorted(sym.items()):
        swaps = [(pads[i], pads[j]) for i, j in m.items() if i != j]
        if directional_shunt and any(fn(p['ours']) != fn(q['ours']) for p, q in swaps):
            return 'NOT SHOWN', 'directional I+/I- labels require a manual orientation row'
        if any((p['numbered_match'] and q['numbered_match']
                and fn(p['jlc']) and fn(q['jlc']) and fn(p['jlc']) != fn(q['jlc'])
                and fn(p['ours']) and fn(q['ours']) and fn(p['ours']) != fn(q['ours']))
               or (label_matches(p['jlc'], p['ours']) and label_matches(q['jlc'], q['ours'])
                   and not label_matches(p['jlc'], q['ours']) and not label_matches(q['jlc'], p['ours']))
               for p, q in swaps):
            why.append(f'{deg}: pin labels'); continue
        d = 0.0
        if body:
            bu, bv = turn(*body, cu, cv, deg); d = math.hypot(bu - body[0], bv - body[1])
            if d >= BODY_MOVE and ours_c:
                gx, gy = place(*body); e = math.hypot(gx - ours_c[0], gy - ours_c[1])
                if e < d / 3:
                    why.append(f'{deg}: body {e:.2f} mm from our F.Fab (turned {d:.2f})'); continue
                if e > 2 * d / 3:
                    return 'BODY TURNED', f'turn {deg}: JLC body {e:.2f} mm from our F.Fab centre; the turn moves it {d:.2f}'
        pp = next((p for p in pads if p['n'] == plus), None) if plus else None
        if pp and any(p is pp for p, q in swaps):
            if fn(pp['ours']) == 'A':
                why.append(f'{deg}: "+" on our + pad'); continue
            return 'MARK WRONG', f'JLC "+" pad {plus} lands on our pin {pp["ours"]!r}'
        same_ours = all(fn(p['ours']) == fn(q['ours']) for p, q in swaps)
        has_named_ours = all(fn(p['ours']) for p, q in swaps)
        if d < BODY_MOVE and ((same_ours and has_named_ours and not unnamed_mismatch) or unpolarised):
            why.append(f'{deg}: no difference'); continue
        return 'NOT SHOWN', f'turn {deg} fits the pads and nothing checked tells it apart'
    return ('irrelevant' if all(w.endswith('no difference') for w in why) else 'shown'), '; '.join(why)


def judge_without_vendor(part):
    pads = [dict(n=q.number, u=q.lx, v=-q.ly, w=q.w, h=q.h, rot=q.angle - part.rot, shape=q.shape, ours=q.pinfunction)
            for q in part.pads if q.copper and q.number]
    sym, _ = symmetries(pads)
    if set(sym) == {90, 180, 270}:
        swapped = [(pads[i], pads[j]) for m in sym.values() for i, j in m.items() if i != j]
        # Only bodies of revolution (1 pad, e.g. round pogo pin) or symmetric pads with explicit identical functions.
        same_fn = not swapped or all(fn(p['ours']) and fn(p['ours']) == fn(q['ours']) for p, q in swapped)
        c = part.fab_centre_local()
        if same_fn and (c is None or math.hypot(*c) < BODY_MOVE):
            return 'irrelevant', 'no JLC record; our footprint is the same under every turn'
    return 'NO VENDOR DATA', 'JLC has no footprint for this LCSC number; its placement is unproven until judged by a person'


def suggest(part, rec):
    from jlcfootprint.resolving import resolve_record
    pads = [JPad(q.number, q.lx, q.ly, q.w, q.h, (q.angle - part.rot) % 360, q.pinfunction, q.shape)
            for q in part.pads if q.number]
    v = resolve_record(pads, part.fpname, rec)
    if v.rotation is None:
        return f'no pad fit ({v.status}, {v.note_text})'
    o = v.origin or (0, 0)
    return f'offsets row: key {part.lcsc or part.mpn}, offset_deg {v.rotation % 360:g}, dx_mm {o[0]:.2f}, dy_mm {o[1]:.2f} ({v.status}, {v.fit}, {v.confidence})'


def gerber_extent(path):
    xs, ys, fmt = [], [], 6
    for line in Path(path).read_text().splitlines():
        if m := re.match(r'%FSLAX\d(\d)Y', line):
            fmt = int(m[1])
        for m in re.finditer(r'([XY])(-?\d+)', line if re.search(r'D0?[123]\*', line) else ''):
            (xs if m[1] == 'X' else ys).append(int(m[2]) / 10 ** fmt)
    return min(xs), min(ys), max(xs), max(ys)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board')
    ap.add_argument('--cpl'); ap.add_argument('--bom'); ap.add_argument('--pcb'); ap.add_argument('--gerber-edge')
    ap.add_argument('--fetch', action='store_true'); ap.add_argument('--suggest', action='store_true')
    ap.add_argument('--tag', default='', help='suffix for the result files (fault replays)')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config)
    board = cfg.load(a.board, a.pcb)
    stage = cfg.out / a.board / 'staging'
    cpl_path = Path(a.cpl or stage / f'{a.board}-cpl.csv'); bom_path = Path(a.bom or stage / f'{a.board}-bom.csv')
    cpl = list(csv.DictReader(open(cpl_path, newline='', encoding='utf-8-sig')))
    bom = list(csv.DictReader(open(bom_path, newline='', encoding='utf-8-sig')))
    lcsc_of, dup_bom = {}, []
    for line in bom:
        for ref in [r.strip() for r in line['Designator'].split(',') if r.strip()]:
            if ref in lcsc_of:
                dup_bom.append(f'{ref}: appears on more than one BOM line')
            lcsc_of[ref] = line['LCSC Part #'].strip().upper()
    cache_path = cfg.table('easyeda_cache')
    cache = json.loads(cache_path.read_text()) if cache_path and cache_path.exists() else {}
    if a.fetch:
        fetch(cache, set(lcsc_of.values()), cache_path)
    manual_path = cfg.table('orientation_manual')
    manual = {}
    if manual_path and manual_path.exists():
        manual = {(r['board'], r['ref'], f"{float(r['cpl_rot']):.3f}"): r['evidence'] for r in csv.DictReader(open(manual_path)) if (r.get('evidence') or '').strip()}

    ox = oy = 0.0; frame_note = 'frame: absolute (Mid Y = -y) assumed'
    if a.gerber_edge:
        g = gerber_extent(a.gerber_edge); e = board.edge
        ox, oy = g[0] - e[0], g[1] - (-e[3])
        frame_note = f'frame from Edge.Cuts Gerber: offset ({ox:+.3f}, {oy:+.3f}) mm'

    rows, blocking = [], list(dup_bom)
    cpl_refs = [r['Designator'] for r in cpl]
    for ref in sorted(set(cpl_refs)):
        if cpl_refs.count(ref) > 1:
            blocking.append(f'{ref}: {cpl_refs.count(ref)} CPL rows')
    assembled = {r for r, p in board.parts.items() if p.assembled}
    for ref in sorted(assembled - set(cpl_refs)):
        blocking.append(f'{ref}: assembled part has no CPL row')
    for ref in sorted(set(cpl_refs) & board.parts.keys() - assembled):
        blocking.append(f'{ref}: unassembled part has a CPL row')
    for ref in sorted(set(cpl_refs) - set(lcsc_of)):
        blocking.append(f'{ref}: CPL row without a BOM line')
    for ref in sorted(set(lcsc_of) - set(cpl_refs)):
        blocking.append(f'{ref}: BOM line without a CPL row')
    dists = []
    for r in cpl:
        ref = r['Designator']; part = board.parts.get(ref)
        X, Y, rot = float(r['Mid X'].rstrip('m')), float(r['Mid Y'].rstrip('m')), float(r['Rotation'])
        lcsc = lcsc_of.get(ref, '')
        row = dict(board=a.board, ref=ref, lcsc=lcsc, footprint=part.fpid if part else '', cpl_x=r['Mid X'], cpl_y=r['Mid Y'],
                   cpl_rot=f'{rot:.3f}', verdict='', evidence='', suggestion='')
        if part is None:
            row.update(verdict='NOT ON BOARD', evidence='CPL names a reference the board does not have'); rows.append(row); continue
        if not re.fullmatch(r'C\d+', lcsc) or part.lcsc != lcsc:
            row.update(verdict='BOM DIFFERS', evidence=f'order BOM {lcsc}, design {part.lcsc}'); rows.append(row); continue
        dists.append(math.hypot((X - ox) - part.x, -(Y - oy) - part.y))
        if r['Layer'].strip().lower() != part.side:
            row.update(verdict='WRONG SIDE', evidence=f"order CPL {r['Layer']}, design {part.side}")
            rows.append(row)
            continue
        if part.side != 'top':
            verdict, ev = 'NOT SHOWN', 'bottom-side placement is not modelled by this check'
        else:
            rec = record(cache, lcsc)
            if rec is None:
                verdict, ev = judge_without_vendor(part)
            else:
                verdict, ev = judge(board, part, rec, X, Y, rot, ox, oy)
                if verdict not in PASS and a.suggest:
                    row['suggestion'] = suggest(part, rec)
        if verdict not in PASS and (a.board, ref, f'{rot:.3f}') in manual:
            verdict, ev = 'manual', f'{verdict} ({ev}); judged: {manual[(a.board, ref, f"{rot:.3f}")]}'
        row.update(verdict=verdict, evidence=ev)
        rows.append(row)
    frame_bad = bool(dists) and statistics.median(dists) > FRAME_MM
    if frame_bad:
        blocking.insert(0, f'FRAME: median CPL point is {statistics.median(dists):.2f} mm from its footprint; '
                           f'the CPL and board frames disagree ({frame_note})')
    blocking += [f"{r['ref']} {r['lcsc']} rot {r['cpl_rot']}: {r['verdict']}: {r['evidence']}" for r in rows if r['verdict'] not in PASS]
    from collections import Counter
    counts = dict(Counter(r['verdict'] for r in rows))
    pcb = a.pcb or cfg.p(cfg.boards[a.board]['pcb'])
    pcbmodel.write_result(cfg, a.board, 'orientation' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts, frame=frame_note),
                          {'pcb': pcb, 'cpl': cpl_path, 'bom': bom_path, 'gerber_edge': a.gerber_edge})
    print(f"{a.board}: {len(rows)} placements {counts}; {frame_note}; {'FAIL' if blocking else 'PASS'}")
    for b in blocking:
        print('  ' + b)
    for r in rows:
        if r['suggestion']:
            print(f"  suggest {r['ref']}: {r['suggestion']}")
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
