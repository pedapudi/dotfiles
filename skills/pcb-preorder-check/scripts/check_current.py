#!/usr/bin/env python3
"""Current screen: every track and via on a net with a continuous current, against the IPC-2221 curve.

The limit is physical, not habitual: copper may heat from the board's hottest ambient up to a working
limit chosen below the laminate's glass transition (config 'current': ambient_c, copper_limit_c). The
customary 10 or 20 K rise is a sizing habit, not a bound; use it only if you mean it.

  tracks  width needed for the net's continuous current (nets table column i_cont_a) at the allowed rise,
          for the layer's copper thickness (read from the board's stack-up). A narrow piece shorter than
          5 track widths is reported for review, not failed: heat spreads into the wider copper either
          side, which the long-conductor curve does not model.
  vias    one barrel (circumference x plating) must carry the whole current, unless the net has enough
          vias in parallel; fewer vias on the net than the current needs is a FAIL, otherwise REVIEW when a
          single via is under-rated (a person checks they share the current).
  pours   nets with a zone are not screened by this curve (current spreads in two dimensions). They are
          UNSCREENED and block until a field solve or a hand calculation is recorded in accepted.csv.

Curve: IPC-2221 I = k * dT^0.44 * A^0.725 (A in mil^2), k = 0.048 external. The internal constant (0.024)
was the external chart halved without test data; IPC-2152's measurements found inner conductors in a
board with planes run no hotter than outer ones of the same section. This script uses the external
constant on all layers unless --ipc-internal (moderately sure of the IPC-2152 reading; quoted from the
standard's summary literature, not re-read here).

What it cannot see: pulse and fault energy (fuse I2t against the track's fusing), current crowding at
pads, heat from parts, and copper in parallel planes. Peak currents in i_peak_a are not screened.

usage: python3 check_current.py <pcbcheck.json> <board> [--pcb F] [--ipc-internal] [--tag T]
"""
import argparse
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

DEFAULTS = dict(ambient_c=50.0,        # the hottest air the board sees in use: set it per board
                copper_limit_c=130.0,  # working limit, below FR-4 Tg 135-140 C (JLC standard FR-4)
                via_plating_mm=0.018,  # hole-wall copper; JLC states about 18-20 um average for standard vias
                outer_oz=None, inner_oz=None)   # override the stack-up if the board file has none
MIL = 0.0254


def amps(area_mm2, rise, k):
    return k * rise ** 0.44 * (area_mm2 / MIL ** 2) ** 0.725


def width_for(i, rise, k, t_mm):
    area_mil2 = (i / (k * rise ** 0.44)) ** (1 / 0.725)
    return area_mil2 * MIL ** 2 / t_mm


def stackup(path):
    t = {}
    root = pcbmodel.parse_sexp(Path(path).read_text())
    setup = pcbmodel.child(root, 'setup')
    st = pcbmodel.child(setup, 'stackup') if setup else None
    for lay in pcbmodel.children(st, 'layer') if st else []:
        name = lay[1]
        th = pcbmodel.child(lay, 'thickness')
        if name.endswith('.Cu') and th:
            t[name] = float(th[1])
    return t


def connected_runs(narrow_segs):
    """Follow narrow traces in series on one net. Stop at junctions and layer changes."""
    endpoints = [(layer, p1, p2) for layer, _, _, p1, p2 in narrow_segs]
    incident = defaultdict(list)
    for idx, (layer, p1, p2) in enumerate(endpoints):
        incident[layer, p1].append(idx)
        incident[layer, p2].append(idx)

    runs, visited = [], set()

    def trace(idx, start):
        layer = start[0]
        widths, lengths = [], []
        while idx not in visited:
            visited.add(idx)
            _, w, length, p1, p2 = narrow_segs[idx]
            widths.append(w)
            lengths.append(length)
            end = (layer, p2 if p1 == start[1] else p1)
            neighbours = incident[end]
            if len(neighbours) != 2:
                break
            idx, start = (neighbours[1] if neighbours[0] == idx else neighbours[0]), end
        runs.append((layer, min(widths), sum(lengths), len(widths)))

    # Exact KiCad coordinates identify the same track endpoint. Start at both
    # ends and junctions so separate arms of a tee do not inflate run length.
    for point, neighbours in incident.items():
        if len(neighbours) != 2:
            for idx in neighbours:
                if idx not in visited:
                    trace(idx, point)
    for idx, (layer, p1, _) in enumerate(endpoints):
        if idx not in visited:
            trace(idx, (layer, p1))   # closed loop with no end or junction
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--pcb'); ap.add_argument('--tag', default='')
    ap.add_argument('--ipc-internal', action='store_true')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config); board = cfg.load(a.board, a.pcb)
    c = {**DEFAULTS, **(cfg.raw.get('current') or {}), **(cfg.boards[a.board].get('current') or {})}
    rise = c['copper_limit_c'] - c['ambient_c']
    thick = stackup(board.path)
    outer = {board.copper_layers[0], board.copper_layers[-1]} if board.copper_layers else {'F.Cu', 'B.Cu'}

    def t_of(layer):
        oz = c['outer_oz'] if layer in outer else c['inner_oz']
        return oz * 0.03479 if oz else thick.get(layer, 0.035)
    accepted = pcbmodel.load_accepted(cfg, a.board, 'current')
    segs, vias = defaultdict(list), defaultdict(list)
    for net, layer, w, p1, p2 in board.tracks:
        segs[net].append((layer, w, math.dist(p1, p2), p1, p2))
    for net, x, y, size, drill in board.vias:
        vias[net].append(drill)
    rows, blocking = [], []
    if rise <= 0:
        blocking.append(f"ambient_c ({c['ambient_c']}) >= copper_limit_c ({c['copper_limit_c']}): no allowed temperature rise")
    elif not board.nets_csv:
        blocking.append('no nets_csv configured: copper current capacity is unproven')
    else:
        for net, r in sorted(board.nets_csv.items()):
            current = (r.get('i_cont_a') or '').strip()
            i = pcbmodel.finite_number(current) if current else 0.0
            if i is None or i < 0:
                blocking.append(f'{net}: invalid continuous current {current!r}')
                continue
            if not i:
                continue
            res, detail = 'PASS', []
            if net in board.zone_nets:
                res = 'UNSCREENED'
                detail.append(f"pour on {','.join(sorted(board.zone_nets[net]))}: needs a field solve or hand calculation")
            narrow = []
            for layer, w, length, p1, p2 in segs.get(net, []):
                k = 0.024 if (a.ipc_internal and layer not in outer) else 0.048
                need = width_for(i, rise, k, t_of(layer))
                if w + 1e-6 < need:
                    narrow.append((layer, w, length, p1, p2))
            short, fails = [], []
            for layer, min_w, tot_len, nseg in connected_runs(narrow):
                k = 0.024 if (a.ipc_internal and layer not in outer) else 0.048
                need = width_for(i, rise, k, t_of(layer))
                if tot_len < 5 * min_w:
                    short.append(f'{layer} {min_w:.2f} mm x {tot_len:.2f} mm ({nseg} seg, needs {need:.2f})')
                else:
                    res = 'FAIL'
                    fails.append((min_w / need, f'{layer} {min_w:.2f} mm run, {tot_len:.1f} mm long ({nseg} seg), needs {need:.2f} mm for {i:g} A at {rise:g} K'))
            if fails:
                fails.sort(key=lambda x: x[0])
                detail.append(fails[0][1])
            if short:
                detail.append(f'{len(short)} short necks under width (review): ' + '; '.join(short[:3]))
                if res == 'PASS':
                    res = 'REVIEW'
            if vias.get(net):
                per = min(amps(math.pi * d * c['via_plating_mm'], rise, 0.048) for d in vias[net])
                if per < i:
                    needed = math.ceil(i / per)
                    if len(vias[net]) < needed and res != 'UNSCREENED':
                        res = 'FAIL'; detail.append(f'{len(vias[net])} vias on the net, {needed} needed at {per:.2f} A each')
                    else:
                        detail.append(f'one via carries {per:.2f} A < {i:g} A: {needed} must share the current ({len(vias[net])} on the net)')
                        res = 'REVIEW' if res == 'PASS' else res
            if res in ('FAIL', 'UNSCREENED') and net in accepted:
                res = 'accepted'; detail.append(f'judged: {accepted[net]}')
            rows.append(dict(net=net, i_cont_a=i, tracks=len(segs.get(net, [])), vias=len(vias.get(net, [])),
                             min_width=min((w for _, w, _, _, _ in segs.get(net, [])), default=''), result=res, detail=' | '.join(detail)))
            if res in ('FAIL', 'UNSCREENED'):
                blocking.append(f'{net} {i:g} A: {res}: ' + ' | '.join(detail))
        if not rows and '__no_power_nets__' not in accepted:
            blocking.append('0 nets with continuous current (i_cont_a > 0) in nets_csv: copper current is unproven')
    counts = dict(Counter(r['result'] for r in rows))
    pcbmodel.write_result(cfg, a.board, 'current' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts, allowed_rise_c=rise,
                               settings=c, stackup_mm=thick, curve='IPC-2221 ' + ('internal on inner layers' if a.ipc_internal else 'external constant on all layers')),
                          {'pcb': board.path, 'nets': cfg.p(cfg.boards[a.board].get('nets_csv'))})
    print(f"{a.board}: {len(rows)} nets with a continuous current, allowed rise {rise:g} K; {counts}; {'FAIL' if blocking else 'PASS'}")
    for b in blocking[:40]:
        print('  ' + b[:260])
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
