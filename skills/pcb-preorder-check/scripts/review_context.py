#!/usr/bin/env python3
"""Build the context file for an independent pin-by-pin review of one board.

An independent reviewer (another model, another person) found real wiring errors that every script here
passed, because the scripts compare the design with tables the designer wrote. The reviewer needs, in one
file: what the board is for, what each subsystem must achieve, and every part with its pads, pin names
and nets as they are on the board that will be built. This writes that file; the brief that goes with it
is references/review-brief-template.md. The reviewer's findings are claims: verify each against the
datasheet before changing the board.

Purpose and goals come from the config, per board:
  "review": {"purpose": "...", "goals": {"SUBSYSTEM": "what it must achieve, with numbers"}, "notes": ["path", ...]}
Parts are grouped by the subsystem column of the parts overlay (or 'UNGROUPED'). Connectors listed in the
mates table are shown with the board and part on the other end. Each net shows its voltage range from the
nets table where one is given.

usage: python3 review_context.py <pcbcheck.json> <board> [--pcb F]
writes <out>/<board>/REVIEW-CONTEXT.md
"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--pcb')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config); board = cfg.load(a.board, a.pcb)
    rv = cfg.boards[a.board].get('review') or {}
    goals = rv.get('goals') or {}
    groups = defaultdict(list)
    for p in sorted(board.parts.values(), key=lambda p: p.ref):
        if p.fitted and (any(q.number for q in p.pads) or p.assembled):
            groups[p.subsystem or 'UNGROUPED'].append(p)
    mates = defaultdict(list)
    mt = cfg.table('mates')
    if mt and mt.exists():
        for m in csv.DictReader(open(mt, newline='', encoding='utf-8')):
            if m['board_a'] == a.board:
                mates[m['ref_a']].append(f"{m['board_b']}:{m['ref_b']} (contacts by {m['map'] or 'marks'}; {m.get('note', '')})")
            if m['board_b'] == a.board:
                mates[m['ref_b']].append(f"{m['board_a']}:{m['ref_a']} (contacts by {m['map'] or 'marks'}; {m.get('note', '')})")

    def rng(net):
        if not net or net.startswith('unconnected-'):
            return ''
        r = pcbmodel.voltage_range(board.nets_csv.get(net))
        if r is None:
            return ' [NO VOLTAGE RANGE]'
        lo, hi, flo, fhi = r
        ftxt = f'fault {flo:g}..{fhi:g} V' if None not in (flo, fhi) else 'NO FAULT RANGE'
        return f' [{lo:g}..{hi:g} V, {ftxt}]'
    out = [f'# Review context: {a.board}', '', f'Board file: `{board.path}` (sha256 {pcbmodel.sha256(board.path)[:16]}).', '',
           '## Board purpose', '', rv.get('purpose') or '(not given: ask the owner what the board must do before reviewing)', '',
           '## Subsystems and their goals', '', '| Subsystem | Parts | Goal |', '|---|---|---|']
    for s in sorted(groups):
        out.append(f"| {s} | {len(groups[s])} | {goals.get(s, '(no goal written)')} |")
    if rv.get('notes'):
        out += ['', '## Design notes to read (claims to check, not authorities)', ''] + [f'- `{n}`' for n in rv['notes']]
    out += ['', '## Every part, by subsystem, with its pads, pin names and nets', '',
            'Pads are as on the board file that will be built: pad number / pin name -> net [normal range, fault range].', '']
    for s in sorted(groups):
        out += [f'### {s}', '']
        for p in groups[s]:
            out.append(f"- **{p.ref}**: {p.value} | MPN {p.mpn or '?'} | LCSC {p.lcsc or '-'} | footprint {p.fpid} | "
                       f"{'assembled' if p.assembled else 'hand-fit or not fitted'}")
            if p.notes:
                out.append(f'  - notes: {p.notes}')
            for m in mates.get(p.ref, []):
                out.append(f'  - mates: {m}')
            pads = {}
            for q in p.pads:
                if q.number and q.copper:
                    pads.setdefault(q.number, q)
            pl = sorted(pads.values(), key=lambda q: (len(q.number), q.number))
            out.append('  - pins: ' + '; '.join(
                f"{q.number}{('/' + q.pinfunction) if q.pinfunction else ''} -> "
                f"{q.net if q.net and not q.net.startswith('unconnected-') else '(no connect)'}{rng(q.net)}" for q in pl))
        out.append('')
    dst = cfg.out / a.board / 'REVIEW-CONTEXT.md'
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text('\n'.join(out))
    missing = [s for s in groups if s not in goals]
    print(f'{a.board}: {sum(len(v) for v in groups.values())} parts in {len(groups)} subsystems -> {dst}'
          + (f'; no goal written for {", ".join(missing)}' if missing else ''))


if __name__ == '__main__':
    main()
