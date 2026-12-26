#!/usr/bin/env python3
"""What was actually checked, part by part, and which fault classes no script covers.

Reads the untagged results under <out>/<board>/ and writes <out>/<board>/coverage.csv: one row per fitted
part with the verdict each check gave it, or '-' where that check did not look at it. A part with no
outside-truth verdict on its pads, pins or placement is listed: that is where a fault would go unseen.

It then prints the fault-class table: each class of fault seen in real orders, the check that can tell
it apart, its state on this board, and what still needs a person. Coverage here means "a check that
compares against an outside source looked at it", not "it is right".

usage: python3 coverage.py <pcbcheck.json> [board ...]
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

FAULTS = [  # class, check that can tell it apart, what a person still does
    ('footprint pads drawn wrong (pitch, size, missing pad)', 'footprints', 'transcribe the land pattern from the datasheet drawing; a row with a page number'),
    ('pin numbers or names swapped against the datasheet', 'pins', 'pin table transcribed from the datasheet; the JLC symbol label column is a second reading'),
    ('part placed turned or shifted by the assembler', 'orientation', 'check JLC\'s own placement preview after upload, before paying'),
    ('CPL in the wrong frame (Y flipped, origin)', 'orientation', '-'),
    ('connector polarity against the moulded marks', 'connectors', 'confirm the + mark on a part in hand before soldering hand-fit connectors'),
    ('two boards disagree across a cable', 'connectors', 'check the cable or lead you will actually use'),
    ('voltage over a pin\'s absolute maximum (incl. missing net/fault ranges)', 'pins', 'derive normal and fault ranges across plug-in, harness fault, rail loss and back-powering'),
    ('wrong part bought (LCSC number, MPN typo)', 'bom', '-'),
    ('part out of stock or short for planned sets across boards', 'supply', 're-run on the order day; check retail stock for hand-fit parts'),
    ('copper too narrow for the current', 'current', 'pours need a field solve or hand calculation'),
    ('sustained dissipation basis (budget-as-heat) and real temp ratings', 'thermal', 'derive realistic sustained workload watts and read temp limits from maker drawings'),
    ('clearance, unrouted net, schematic mismatch', 'drc', 'DRC checks the board against its own rules: check the rules against the fab'),
    ('wrong value, wrong circuit, unstable loop, heat on wrong board', None, 'architecture heat review, analysis, netlist SPICE, independent review (review_context.py)'),
    ('silkscreen, labels, assembly sense, access for hand-fit parts', None, 'render review (top, bottom, assembly views)'),
]


def load(cfg, board, chk):
    f = cfg.out / board / f'{chk}.csv'
    j = cfg.out / board / f'{chk}.json'
    rows = list(csv.DictReader(open(f, newline='', encoding='utf-8'))) if f.exists() and f.stat().st_size else []
    res = json.loads(j.read_text()) if j.exists() else None
    return rows, res


def worst_verdict(vs):
    passes = {'PASS', 'pass', 'shown', 'irrelevant', 'manual', 'accepted'}
    return max(vs, key=lambda v: 0 if v in passes else 1 if v == 'REVIEW' else 2)


def main():
    cfg = pcbmodel.Config(sys.argv[1])
    for b in sys.argv[2:] or list(cfg.boards):
        board = cfg.load(b)
        per = defaultdict(dict)
        status = {}
        for chk, key, field in (('orientation', 'ref', 'verdict'), ('footprints', 'ref', 'result'),
                                ('pins', 'ref', 'result'), ('thermal', 'ref', 'result')):
            rows, res = load(cfg, b, chk)
            status[chk] = res.get('verdict') if res else 'not run'
            agg = defaultdict(list)
            for r in rows:
                agg[r[key]].append(r[field])
            for ref, vs in agg.items():
                per[ref][chk] = worst_verdict(vs)
        rows, res = load(cfg, b, 'bom')
        status['bom'] = res.get('verdict') if res else 'not run'
        for r in rows:
            for ref in r['refs'].split():
                per[ref]['bom'] = r['result']
        rows, res = load(cfg, '_system', 'connectors')
        status['connectors'] = res.get('verdict') if res else 'not run'
        conn_agg = defaultdict(list)
        for r in rows:
            if r['board'] == b:
                conn_agg[r['ref'].split('<->')[0]].append(r['result'])
            if '<->' in r['ref']:
                mate_board, mate_ref = r['ref'].split('<->', 1)[1].split(':', 1)
                if mate_board == b:
                    conn_agg[mate_ref].append(r['result'])
        for ref, vs in conn_agg.items():
            per[ref]['connectors'] = worst_verdict(vs)
        _, sres = load(cfg, '_system', 'supply')
        status['supply'] = sres.get('verdict') if sres else 'not run'
        for chk in ('drc', 'current'):
            _, res = load(cfg, b, chk)
            status[chk] = res.get('verdict') if res else 'not run'
        out, blind = [], []
        for ref, p in sorted(board.parts.items()):
            has_cu = any(q.copper and q.number for q in p.pads)
            if not p.fitted or (not has_cu and not p.assembled):
                continue
            row = dict(ref=ref, mpn=p.mpn, assembled=int(p.assembled),
                       **{c: per[ref].get(c, '-') for c in ('footprints', 'pins', 'orientation', 'bom', 'connectors', 'thermal')})
            out.append(row)
            multi = sum(1 for q in p.pads if q.copper and q.number) >= 2
            outside = [c for c in ('footprints', 'pins', 'orientation') if row[c] != '-']
            if multi and not outside:
                blind.append(ref)
        cov_path = cfg.out / b / 'coverage.csv'
        cov_path.parent.mkdir(parents=True, exist_ok=True)
        if out:
            with open(cov_path, 'w', newline='', encoding='utf-8') as f:
                w = csv.DictWriter(f, list(out[0].keys()), lineterminator='\n'); w.writeheader(); w.writerows(out)
        elif cov_path.exists():
            cov_path.write_text('', encoding='utf-8')
        print(f'{b}: {len(out)} fitted parts; checks: ' + ', '.join(f'{k} {v}' for k, v in status.items()))
        n = lambda c: sum(r[c] != '-' for r in out)
        print(f"  parts looked at: footprints {n('footprints')}, pins {n('pins')}, orientation {n('orientation')}, bom {n('bom')}, thermal {n('thermal')}")
        if blind:
            print(f'  {len(blind)} multi-pad parts with no outside-truth check on pads, pins or placement: {" ".join(blind[:30])}')
        print('  fault class -> check (state) | still needs a person')
        for cls, chk, human in FAULTS:
            print(f"   {cls:<72} {(chk or 'no script'):<12} {status.get(chk, '') if chk else '':<8} | {human}")


if __name__ == '__main__':
    main()
