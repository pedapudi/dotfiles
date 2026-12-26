#!/usr/bin/env python3
"""Thermal input and part-rating audit: sustained dissipation basis, real temperature ratings, board heat map.

Why: a logic board's thermal model charged each microcontroller module its supply budget (5 V x 200 mA)
and worst-case transceiver/switch currents as continuous heat, making the board look hot (~21 W vs ~6.5 W
actual sustained) and nearly forcing a swap to a scarce spring contact. Meanwhile, contact and USB-C
receptacle temperature limits had been assumed 85 C instead of read from their drawings (70 C and 80 C).
Budgets size supplies; thermal models need realistic sustained dissipation and real drawing limits.

Table (per board, config 'thermal_csv'):
  ref               component reference (or pattern like POGO_XIAO* matching a group of identical parts)
  p_sustained_w     realistic sustained heat dissipated in this part (W) during normal workload
  p_full_service_w  optional: heat (W) in a full-service stress case (e.g. all USB ports at 3 A)
  workload_basis    cited datasheet/workload derivation (never a raw supply budget)
  t_max_c           maximum operating temperature (C) read from the maker's drawing/datasheet
  t_source          document, revision and page for t_max_c ('assumed' is rejected as UNPROVEN)
  t_modeled_c       optional: modeled board/junction/site temperature (C) at hottest ambient
  model_source      optional: thermal model or calculation file producing t_modeled_c

Checks:
  1. Every fitted power-dissipating part on the board (regulators, power switches/eFuses, power MOSFETs,
     power inductors, shunts, MCU modules, transceivers, USB hubs, power resistors/diodes, PTC fuses) has
     a row with numeric p_sustained_w and a non-empty workload_basis.
  2. Every listed row has numeric t_max_c and a non-empty t_source (rejects 'assumed'/'TBD'/'?' sources).
  3. Blocks rows whose workload_basis gives a supply budget or fault current without a sustained workload.
  4. Where t_modeled_c is given, checks t_modeled_c <= t_max_c (FAIL if over).
  5. Sums board-level sustained and full-service heat; if config 'thermal.max_board_w' is set, fails when
     sustained dissipation exceeds the ceiling for the board.

usage: python3 check_thermal.py <pcbcheck.json> <board> [--pcb F] [--tag T] [--init OUT.csv]
"""
import argparse
import csv
import fnmatch
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

POWER_REF = re.compile(r'^(U|Q|L|F|FB|PS|REG|VR|D_PWR|D_BUCK|D_RAW|D_BRAKE|R_SHUNT|R_BLEED|R_DAMP|R_PCH)', re.I)
POWER_FP = re.compile(r'TO-263|TOLL|HSOF|SOIC|QFN|VQFN|DFN|SOT-223|DPAK|D2PAK|2512|IND_|SHUNT|XIAO|Module|PTC|1812', re.I)
SIGNAL_ONLY_REF = re.compile(r'^(TP|FID|H|MH|J_SOCKET|U_REF|U_CHOP_REF|U_CUT_REF|U_BUCK_TEMP|U_TEMP)', re.I)
BUDGET_WORDS = re.compile(r'\b(budget|allowance|supply max|fault current|worst-case short)\b', re.I)
SUSTAINED_WORDS = re.compile(r'\b(duty|workload|sustained|typical|measured|curve|efficiency|derat|nominal|avg|average|actual|idle|mA at)\b', re.I)
ASSUMED_WORDS = re.compile(r'\b(assumed|assume|guess|tbd|unknown|estimate)\b|\?', re.I)


fnum = pcbmodel.finite_number


def needs_thermal_row(part):
    """Heuristic for fitted parts that dissipate meaningful power or host power conversion."""
    if not part.fitted or not part.pads:
        return False
    if SIGNAL_ONLY_REF.match(part.ref):
        return False
    if part.ref.startswith(('LED', 'FID', 'TP', 'MH')):
        return False
    copper_pads = {q.number for q in part.pads if q.copper and q.number}
    # Active ICs/modules (U), power inductors (L, not LED), fuses/PTCs (F, not FID)
    if re.match(r'^(U|L|F)(?![A-Za-z])', part.ref) or re.match(r'^(U|L|F)_', part.ref):
        return True
    # Power MOSFETs/BJTs (Q in power packages) and power diodes/resistors/shunts
    if POWER_REF.match(part.ref) and POWER_FP.search(part.fpid):
        return True
    return False


def match_row(ref, table_rows):
    exact = next((r for r in table_rows if r['ref'].strip() == ref), None)
    return exact or next((r for r in table_rows if fnmatch.fnmatchcase(ref, r['ref'].strip())), None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board'); ap.add_argument('--pcb'); ap.add_argument('--tag', default='')
    ap.add_argument('--init', help='write a starter thermal.csv template for this board and exit')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config); board = cfg.load(a.board, a.pcb)
    bcfg = cfg.boards[a.board]
    tcfg = {**(cfg.raw.get('thermal') or {}), **(bcfg.get('thermal') or {})}
    candidates = [p for p in sorted(board.parts.values(), key=lambda p: p.ref) if needs_thermal_row(p)]

    if a.init:
        dst = Path(a.init)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(dst, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(['ref', 'p_sustained_w', 'p_full_service_w', 'workload_basis', 't_max_c', 't_source', 't_modeled_c', 'model_source'])
            for p in candidates:
                w.writerow([p.ref, '', '', '', '', '', '', ''])
        print(f'wrote starter thermal table with {len(candidates)} candidate power/active parts to {dst}')
        return

    tpath = cfg.p(bcfg.get('thermal_csv'))
    accepted = pcbmodel.load_accepted(cfg, a.board, 'thermal')
    rows, blocking, review = [], [], []
    tot_sus = tot_full = 0.0

    if not tpath or not tpath.exists():
        msg = (f'no thermal_csv configured ({len(candidates)} power/active parts have unproven sustained dissipation '
               f'and temperature ratings; run with --init to create a template)')
        if '__no_thermal__' in accepted:
            rows.append(dict(ref='*', mpn='', p_sustained_w='', p_full_service_w='', t_max_c='', t_modeled_c='',
                             result='accepted', detail=f'{msg}; judged: {accepted["__no_thermal__"]}'))
        else:
            rows.append(dict(ref='*', mpn='', p_sustained_w='', p_full_service_w='', t_max_c='', t_modeled_c='',
                             result='UNPROVEN', detail=msg))
            blocking.append(msg)
    else:
        trows = [r for r in csv.DictReader(open(tpath, newline='', encoding='utf-8')) if (r.get('ref') or '').strip() and not r['ref'].startswith('#')]
        required = {p.ref for p in candidates}
        fitted = sorted((p for p in board.parts.values() if p.fitted), key=lambda p: p.ref)
        for part in fitted:
            row = match_row(part.ref, trows)
            if row is None and part.ref not in required:
                continue
            row = row or {}
            ps = fnum(row.get('p_sustained_w'))
            pf = fnum(row.get('p_full_service_w'))
            tmax = fnum(row.get('t_max_c'))
            tmod = fnum(row.get('t_modeled_c'))
            wb = (row.get('workload_basis') or '').strip()
            ts = (row.get('t_source') or '').strip()
            why = []
            for key, value, nonnegative in (('p_sustained_w', ps, True),
                                             ('p_full_service_w', pf, True),
                                             ('t_modeled_c', tmod, False)):
                supplied = (row.get(key) or '').strip()
                if (supplied and value is None) or (nonnegative and value is not None and value < 0):
                    why.append(f'invalid {key}')
            if part.ref in required and ps is None:
                why.append('missing sustained dissipation for a power or active part')
            if (part.ref in required or ps or pf) and not wb:
                why.append('missing workload_basis (cite datasheet and duty)')
            elif BUDGET_WORDS.search(wb) and not SUSTAINED_WORDS.search(wb):
                why.append('workload_basis gives a budget without a sustained workload')
            if tmax is None:
                why.append('missing or invalid t_max_c')
            if not ts or ASSUMED_WORDS.search(ts):
                why.append(f't_source missing or assumed ({ts or "blank"}): read rating from maker drawing')
            res = 'UNPROVEN' if why else 'PASS'
            if tmod is not None and tmax is not None and tmod > tmax:
                res = 'FAIL'
                why.append(f'modeled {tmod:g} C exceeds rating {tmax:g} C')
            if res != 'PASS' and part.ref in accepted:
                res = 'accepted'
                why.append(f'judged: {accepted[part.ref]}')
            if ps is not None and ps >= 0:
                tot_sus += ps
            if pf is not None and pf >= 0:
                tot_full += pf
            elif ps is not None and ps >= 0:
                tot_full += ps
            rows.append(dict(ref=part.ref, mpn=part.mpn, p_sustained_w='' if ps is None else f'{ps:g}',
                             p_full_service_w='' if pf is None else f'{pf:g}',
                             t_max_c='' if tmax is None else f'{tmax:g}',
                             t_modeled_c='' if tmod is None else f'{tmod:g}',
                             result=res, detail='; '.join(why)))
            if res in ('FAIL', 'UNPROVEN'):
                blocking.append(f'{part.ref} {part.mpn}: {res}: {"; ".join(why)}')
        for row in trows:
            pat = row['ref'].strip()
            if not any(fnmatch.fnmatchcase(p.ref, pat) for p in fitted):
                blocking.append(f'thermal.csv row {pat!r} matches no fitted part')

        max_w = fnum(tcfg.get('max_board_w'))
        if 'max_board_w' in tcfg and (max_w is None or max_w < 0):
            blocking.insert(0, 'thermal.max_board_w must be a finite non-negative value')
        if max_w is not None and tot_sus > max_w:
            msg = f'board sustained heat {tot_sus:.2f} W exceeds architecture ceiling {max_w:g} W (review heat placement)'
            if '__board_heat__' not in accepted:
                blocking.insert(0, msg)
            else:
                review.insert(0, f'{msg}; judged: {accepted["__board_heat__"]}')

    counts = dict(Counter(r['result'] for r in rows))
    inputs = {'pcb': a.pcb or cfg.p(bcfg['pcb'])}
    if tpath and tpath.exists():
        inputs['thermal_csv'] = tpath
    pcbmodel.write_result(cfg, a.board, 'thermal' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, review=review, counts=counts,
                               total_sustained_w=round(tot_sus, 3), total_full_service_w=round(tot_full, 3),
                               candidate_parts=len(candidates)),
                          inputs)
    print(f"{a.board}: thermal {len(rows)} rows {counts}; sustained {tot_sus:.2f} W (full-service {tot_full:.2f} W); "
          f"{'FAIL' if blocking else 'PASS'}")
    for b in blocking[:40]:
        print('  ' + b[:260])
    for rv in review[:20]:
        print('  REVIEW ' + rv[:260])
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
