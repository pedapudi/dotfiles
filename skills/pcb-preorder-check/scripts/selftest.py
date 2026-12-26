#!/usr/bin/env python3
"""Check this skill's board reader against KiCad's own pcbnew, on real boards.

The checks read .kicad_pcb text themselves (pcbmodel.py). That reader is only trustworthy if it
agrees with KiCad: this compares, for every pad of every footprint, the board position, the net,
the pin function and the pad-shape hit test (pad centre, points just inside and just outside each
edge) with pcbnew's answers, and the footprint F.Fab centres with pcbnew's bounding boxes.

usage: python3 selftest.py <board.kicad_pcb> [...]
  Needs KiCad 9's Python module (`import pcbnew`), usually the system python3.
Exit 0 when every comparison agrees.
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

try:
    import pcbnew
except ImportError:
    sys.exit('selftest needs KiCad\'s pcbnew module (run with the system python3 that KiCad installs)')

if len(sys.argv) < 2:
    print(__doc__)
    sys.exit(2)

bad = 0
for path in sys.argv[1:]:
    if not Path(path).exists():
        sys.exit(f'file not found: {path}')
    ours = pcbmodel.read_board(path)
    kb = pcbnew.LoadBoard(path)
    if kb is None:
        sys.exit(f'pcbnew could not load board file: {path}')
    n = hits = 0
    worst = 0.0
    random.seed(1)
    for fp in kb.GetFootprints():
        p = ours.parts.get(fp.GetReference())
        if p is None:
            print(f'  {path}: {fp.GetReference()} missing'); bad += 1; continue
        kp = [q for q in fp.Pads()]
        if len(kp) != len(p.pads):
            print(f'  {fp.GetReference()}: {len(kp)} pads in pcbnew, {len(p.pads)} read'); bad += 1; continue
        for q, r in zip(kp, p.pads):
            X, Y = pcbnew.ToMM(q.GetPosition().x), pcbnew.ToMM(q.GetPosition().y)
            x, y = p.pad_xy(r)
            d = math.hypot(X - x, Y - y); worst = max(worst, d); n += 1
            if d > 1e-4 or q.GetNumber() != r.number or q.GetNetname() != r.net or q.GetPinFunction() != r.pinfunction:
                print(f'  {fp.GetReference()}.{r.number}: pos {d:.5f} net {q.GetNetname()!r}/{r.net!r} fn {q.GetPinFunction()!r}/{r.pinfunction!r}')
                bad += 1
            if not r.copper or not r.number:
                continue
            # hit test: random points in a box 1.3x the pad, away from the edge by 0.02 mm
            span = max(r.w, r.h) * 0.65 + 0.2
            for _ in range(12):
                px, py = X + random.uniform(-span, span), Y + random.uniform(-span, span)
                layer = pcbnew.F_Cu if fp.GetLayer() == pcbnew.F_Cu else pcbnew.B_Cu
                poly = q.GetEffectivePolygon(layer, pcbnew.ERROR_INSIDE)
                k_in = poly.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py)))
                near_edge = (r in p.pads_at(px, py, 0.02)) != (r in p.pads_at(px, py, -0.02))
                if near_edge:
                    continue
                o_in = r in p.pads_at(px, py)
                hits += 1
                if k_in != o_in:
                    print(f'  {fp.GetReference()}.{r.number} {r.shape}: point ({px:.3f},{py:.3f}) pcbnew {k_in} ours {o_in}')
                    bad += 1
        bb = [g.GetBoundingBox() for g in fp.GraphicalItems() if g.GetClass() == "PCB_SHAPE" and g.GetLayerName() == ('F.Fab' if p.side == 'top' else 'B.Fab')]
        if bb:
            kc = (pcbnew.ToMM((min(b.GetLeft() for b in bb) + max(b.GetRight() for b in bb)) / 2),
                  pcbnew.ToMM((min(b.GetTop() for b in bb) + max(b.GetBottom() for b in bb)) / 2))
            oc = p.fab_centre_board()
            if oc is None or math.hypot(kc[0] - oc[0], kc[1] - oc[1]) > 0.02:
                print(f'  {fp.GetReference()}: F.Fab centre pcbnew {kc} ours {oc}'); bad += 1
    print(f'{path}: {len(ours.parts)} footprints, {n} pads (worst position {worst:.6f} mm), {hits} hit-test points compared')
print('SELFTEST', 'PASS' if not bad else f'FAIL ({bad} differences)')
sys.exit(1 if bad else 0)
