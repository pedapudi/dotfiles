#!/usr/bin/env python3
"""Pin by pin, against the maker's datasheet: pad set, pin names, voltage limits and required connections.

Inputs, all plain tables a third party can re-check against the datasheets:
  the board          every pad's net and pin name, read from the .kicad_pcb (what will be built)
  pins/<MPN>.csv     one per part type, transcribed from the maker's datasheet (outside truth):
                     pin,datasheet_name,type,abs_max_v,abs_min_v,required,source[,rec_max_v,rec_min_v]
                     type: power_in|ground|input|output|bidir|open_drain|analog|passive|nc|exposed_pad
                     limits in volts against the part's own ground, or relative to another pin as
                     NAME+V / NAME-V (reported for review); rec_* is the recommended operating range.
                     required: ';'-separated gnd | must not float | pull-up | pull-down | leave open |
                     tie to <net or pin name> | free text (reported for review). A source starting with
                     'UNSURE:' is reported for review.
  nets CSV           net,normal_min_v,normal_max_v,fault_min_v,fault_max_v,basis: each net's range in
                     normal operation and in the faults the design analyses (surge, battery range).
  EasyEDA cache      optional: JLC's symbol pin labels for the LCSC number, a second outside reading of
                     the pin table (catches transcription errors in pins/*.csv).

Checks per pin: the footprint's pads equal the datasheet's pins; the board's pin name against the
datasheet name (REVIEW when they differ); normal range within the recommended range and fault range
within the absolute maximum; required connections; floating inputs; two push-pull outputs on one net;
exposed pads connected; every copper net on the board has a normal and fault voltage range in nets.csv
(missing ranges report UNPROVEN and block rather than passing silently). Results PASS, FAIL, UNPROVEN,
REVIEW (a person judges), NOFILE (no datasheet table).

What it cannot see: a footprint whose pads are numbered right but drawn in the wrong place
(check_footprints.py), a placement turned on the board (check_orientation.py), a pin table transcribed
wrong in the same way as the schematic (the JLC label column is the cross-check), or anything about
values and behaviour (analysis and simulation).

usage: python3 check_pins.py <pcbcheck.json> <board> [--pcb F] [--tag T]
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'vendor')]
import pcbmodel  # noqa: E402


fnum = pcbmodel.finite_number


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--pcb'); ap.add_argument('--tag', default='')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config); board = cfg.load(a.board, a.pcb)
    pins_dir = cfg.table('pins_dir')
    nets = board.nets_csv
    accepted = pcbmodel.load_accepted(cfg, a.board, 'pins')

    def rng(net):
        return pcbmodel.voltage_range(nets.get(net))

    def is_gnd(net):
        r = rng(net)
        if r is not None:
            return r[0] == 0 and r[1] == 0
        return bool(re.fullmatch(r'(.*[_/])?(A|P|D|PWR_|LOGIC_)?GND\d*', net or '', re.I))

    pads = defaultdict(dict); on_net = defaultdict(list)
    for p in board.parts.values():
        for q in p.pads:
            if q.number and q.copper:
                pads[p.ref].setdefault(q.number, q)
                if q.net and not q.net.startswith('unconnected-'):
                    on_net[q.net].append((p.ref, q.number))
    for k in on_net:
        on_net[k] = sorted(set(on_net[k]))

    def polarised(part):
        fns = {pcbmodel.norm(q.pinfunction) for q in part.pads}
        return bool(fns & {'A', 'K', 'ANODE', 'CATHODE'}) or part.ref.startswith(('D', 'LED', 'TVS')) or \
            bool(re.search(r'CP_|LED_|Diode|D_SOD|D_SMA|D_SMB|D_SMC|SOD-', part.fpid))
    tables = {}
    for ref, part in board.parts.items():
        if not part.fitted:
            continue
        n = len(pads[ref])
        if n >= 3 or (n == 2 and polarised(part)):
            key = pcbmodel.mpn_key(part.mpn or part.value)
            f = pins_dir / f'{key}.csv' if pins_dir else None
            tables[ref] = ({r['pin']: r for r in csv.DictReader(open(f, newline='', encoding='utf-8'))} if f and f.exists() else None, key)
    ptype = {}
    for ref, (t, _) in tables.items():
        for pad in pads[ref]:
            ptype[(ref, pad)] = t[pad]['type'] if t and pad in t else '?'
    typ = lambda ref, pad: ptype.get((ref, pad), 'passive')

    def defined(net, me):
        if is_gnd(net):
            return True
        return any(typ(*x) not in ('input', 'analog', 'nc', 'open_drain', '?') for x in on_net[net] if x != me)

    def resistor_to(net, me, want):
        for ref, pad in on_net[net]:
            if re.match(r'R(?![A-Za-z]{2,})', ref) and len(pads[ref]) == 2 and (ref, pad) != me:
                other = [q.net for n, q in pads[ref].items() if n != pad][0]
                rg = rng(other)
                if want == 'up' and ((rg and rg[1] > 0) or (not rg and other and not is_gnd(other))):
                    return ref
                if want == 'down' and is_gnd(other):
                    return ref
        return None

    # JLC symbol labels (second outside reading)
    vendor = {}
    cp = cfg.table('easyeda_cache')
    if cp and cp.exists():
        from jlcfootprint import easyeda_parse as ep
        cache = json.loads(cp.read_text())
        for ref, part in board.parts.items():
            c = cache.get(part.lcsc) or {}
            if c.get('hit') and c.get('sym') and 'error' not in c['sym']:
                try:
                    vendor[ref] = {q.number: q.label for q in ep.parse_symbol_response(c['sym'], c['hit']['symbol_uuid']).pins}
                except Exception:  # noqa: BLE001
                    pass

    out = []
    def fmt_range(r):
        if not r:
            return ''
        flo = '?' if r[2] is None else f'{r[2]:g}'
        fhi = '?' if r[3] is None else f'{r[3]:g}'
        return f'{r[0]:g}..{r[1]:g} (fault {flo}..{fhi})'

    def emit(ref, pad, name, bname, net, rules, result, detail, vlabel=''):
        r = rng(net) if net else None
        res = result
        acc_key = f'{ref}.{pad}' if pad else ref
        ev = accepted.get(acc_key) or accepted.get(ref)
        if result == 'UNPROVEN' and net:
            ev = ev or accepted.get(f'NET:{net}')
        if result in ('FAIL', 'NOFILE', 'UNPROVEN') and ev:
            res, detail = 'accepted', f"{result}: {detail}; judged: {ev}"
        mpn = board.parts[ref].mpn if ref in board.parts else ''
        out.append(dict(ref=ref, mpn=mpn, pin=pad, datasheet_name=name, board_name=bname, jlc_label=vlabel, net=net,
                        range=fmt_range(r), rules=rules, result=res, detail=detail))

    for ref, (t, key) in sorted(tables.items()):
        if t is None:
            emit(ref, '', '', '', '', 'pins file', 'NOFILE', f'no {key}.csv in the pins folder'); continue
        for pin in sorted(set(t) - set(pads[ref]), key=lambda s: (len(s), s)):
            emit(ref, pin, t[pin]['datasheet_name'], '', '', 'pad set', 'FAIL', 'datasheet pin has no footprint pad')
        for pad, q in sorted(pads[ref].items(), key=lambda kv: (len(kv[0]), kv[0])):
            net = q.net if q.net and not q.net.startswith('unconnected-') else ''
            vl = vendor.get(ref, {}).get(pad, '')
            if pad not in t:
                emit(ref, pad, '', q.pinfunction, net, 'pad set', 'FAIL', 'footprint pad not in datasheet pin table', vl); continue
            d = t[pad]; res = []
            add = lambda rule, ok, why='': res.append((rule, ok, why))
            if q.pinfunction and pcbmodel.norm(d['datasheet_name']) != pcbmodel.norm(q.pinfunction):
                add('name', None, f"board '{q.pinfunction}' vs datasheet '{d['datasheet_name']}'")
            if vl and not re.fullmatch(r'\d+', vl) and not same_label(vl, d['datasheet_name']):
                add('jlc label', None, f"JLC symbol '{vl}' vs datasheet '{d['datasheet_name']}'")
            r = rng(net) if net else None
            for lim, side, which in ((d.get('abs_max_v'), 'max', 3), (d.get('abs_min_v'), 'min', 2),
                                     (d.get('rec_max_v'), 'rec max', 1), (d.get('rec_min_v'), 'rec min', 0)):
                if not lim or not net:
                    continue
                if fnum(lim) is None:
                    add(side, None, f'relative limit {lim}'); continue
                if r is None:
                    add(side, 'UNPROVEN', 'net has no voltage range'); continue
                v = r[which]
                if v is None:
                    add(side, 'UNPROVEN', 'net has no fault voltage range'); continue
                ok = v <= fnum(lim) if 'max' in side else v >= fnum(lim)
                add(side, ok, f"{'fault' if which > 1 else 'normal'} {v:g} vs {lim}")
            for req in [x.strip() for x in (d.get('required') or '').split(';') if x.strip()]:
                ql = req.lower()
                if ql == 'gnd':
                    add(req, bool(net) and is_gnd(net), net)
                elif ql == 'must not float':
                    add(req, bool(net) and defined(net, (ref, pad)), net or 'unconnected')
                elif ql == 'pull-up':
                    x = bool(net) and resistor_to(net, (ref, pad), 'up'); unused = not net or len(on_net[net]) <= 1
                    add(req, True if x else None if unused else False, x or ('pin unused' if unused else 'none on this board'))
                elif ql == 'pull-down':
                    x = bool(net) and resistor_to(net, (ref, pad), 'down'); add(req, bool(x), x or 'none')
                elif ql == 'leave open':
                    add(req, not net or len(on_net[net]) <= 1, net)
                elif ql.startswith('tie to '):
                    tgt = req[7:].strip()
                    same = {qq.net for n, qq in pads[ref].items() if pcbmodel.norm(qq.pinfunction) == pcbmodel.norm(tgt)
                            or pcbmodel.norm(t.get(n, {}).get('datasheet_name', '')) == pcbmodel.norm(tgt)}
                    add(req, bool(net) and (net == tgt or net in same), net)
                else:
                    add(req, None, 'free text')
            if d['type'] in ('input', 'analog') and (not net or not defined(net, (ref, pad))):
                add('floating input', False, net or 'unconnected')
            if d['type'] == 'output' and net and not is_gnd(net):
                drivers = [x for x in on_net[net] if typ(*x) == 'output']
                if len({x for x, _ in drivers}) > 1:
                    add('one driver', False, ' '.join(f'{x}.{y}' for x, y in drivers))
            if d['type'] == 'exposed_pad':
                add('exposed pad connected', bool(net), net or 'unconnected')
            if d['type'] == 'nc' and net and len(on_net[net]) > 1:
                add('nc pin', None, f'connected to {net}')
            if (d.get('source') or '').startswith('UNSURE'):
                add('table row unsure', None, d['source'][:200])
            result = 'FAIL' if any(ok is False for _, ok, _ in res) else \
                'UNPROVEN' if any(ok == 'UNPROVEN' for _, ok, _ in res) else \
                'REVIEW' if any(ok is None for _, ok, _ in res) else 'PASS'
            emit(ref, pad, d['datasheet_name'], q.pinfunction, net, ' | '.join(x for x, _, _ in res), result,
                 ' | '.join(f'{x}: {w}' for x, ok, w in res if ok is not True), vl)

    # Whole-board net voltage-range completeness: every named copper net on the board must carry a normal
    # and fault range in nets.csv, so new nets (and nets touching only 2-pin parts) cannot pass silently.
    no_range, no_fault, no_basis = [], [], []
    copper_nets = set(on_net) | set(board.zone_nets)
    copper_nets.update(t[0] for t in board.tracks)
    copper_nets.update(v[0] for v in board.vias)
    for net in sorted(n for n in copper_nets if n and not n.startswith('unconnected-')):
        r = rng(net)
        if r is None:
            no_range.append(net)
            emit(f'NET:{net}', '', '', '', net, 'net voltage range', 'UNPROVEN',
                 'copper net has no normal voltage range in nets.csv')
        else:
            if r[2] is None or r[3] is None:
                no_fault.append(net)
                emit(f'NET:{net}', '', '', '', net, 'net fault range', 'UNPROVEN',
                     'copper net has no fault voltage range in nets.csv (plug-in, harness fault, rail loss)')
            if not (nets.get(net, {}).get('basis') or '').strip():
                no_basis.append(net)

    counts = dict(Counter(r['result'] for r in out))
    blocking = [f"{r['ref']}{('.' + r['pin']) if r['pin'] else ''} {r['mpn']}: {r['result']}: {r['detail']}".strip()
                for r in out if r['result'] in ('FAIL', 'NOFILE', 'UNPROVEN')]
    pcbmodel.write_result(cfg, a.board, 'pins' + a.tag, out,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts,
                               nets_without_range=no_range, nets_without_fault_range=no_fault,
                               nets_without_basis=no_basis,
                               review=sum(r['result'] == 'REVIEW' for r in out)),
                          {'pcb': a.pcb or cfg.p(cfg.boards[a.board]['pcb']), 'nets': cfg.p(cfg.boards[a.board].get('nets_csv'))})
    print(f"{a.board}: {len(tables)} parts with pin tables needed, {len(out)} rows {counts}; "
          f"{len(no_range)} nets without normal range, {len(no_fault)} without fault range; {'FAIL' if blocking else 'PASS'}")
    for b in blocking[:60]:
        print('  ' + b[:300])
    sys.exit(1 if blocking else 0)


POL = {'+': 'A', 'A': 'A', 'ANODE': 'A', 'POS': 'A', '-': 'K', 'K': 'K', 'C': 'K', 'CATHODE': 'K', 'NEG': 'K'}


def same_label(jlc, ours):
    """JLC's free-text symbol label names the same pin as the datasheet: equal after normalising, one of
    its '/'-separated names, or the same polarity term (+/A/anode, -/K/C/cathode)."""
    a, b = pcbmodel.norm(jlc), pcbmodel.norm(ours)
    if a == b or b in {pcbmodel.norm(x) for x in re.split(r'[/|]', jlc)}:
        return True
    pa, pb = POL.get(jlc.strip().upper()), POL.get(ours.strip().upper())
    return pa is not None and pa == pb


if __name__ == '__main__':
    main()
