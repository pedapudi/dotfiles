#!/usr/bin/env python3
"""Every assembled part's catalogue identity, supply and cost, read live from the assembler's catalogue.

Outside truth: JLCPCB's public component record for each LCSC number (read-only, no login). For each
distinct part on the board it checks:
  identity  the catalogue's model number is the MPN the design names (a typo'd LCSC number buys a
            different part; REVIEW when the names differ only in suffix, FAIL when unrelated)
  supply    stock divided by planned purchase quantity, including assembly loss and order minimums.
            A shortfall fails. Below 3 times need, review the risk of other buyers using the reel.
  class     Basic / Preferred Extended / Extended: each Extended type costs a per-order loading fee
  cost      parts, Extended fees and fixed per-design fees for 1, 2 and 5 sets, per board
Explicitly hand-fitted parts are listed with their MPN for the buyer. This script cannot see retail
(Amazon, DigiKey) stock.

Fees are configuration, not looked up: the config 'fees' block (defaults below, JLC as quoted
2026-12 in a real order form). Confirm them in the live quote; the per-type fee dominates at 1-5 sets.

What it cannot see: whether the MPN is the right part for the circuit (the pin and footprint checks
and the design review), counterfeit or lot problems, price changes after the read, and stock that
JLC's API reports but cannot allocate.

usage: python3 check_bom.py <pcbcheck.json> <board> [--pcb F] [--sets 1,2,5] [--tag T]
       python3 check_bom.py <pcbcheck.json> --all [--boards b1,b2,...] [--sets 1,2,5] [--tag T]
  --all sums assembly demand across boards (accounting for each board's boards_per_set) and checks
  shared parts against live JLC stock, writing _system/supply.csv and _system/supply.json.
"""
import argparse
import datetime
import json
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

DETAIL = 'https://jlcpcb.com/api/overseas-pcb-order/v1/smtComponentShopCart/getComponentDetail?componentCode='
FEES = dict(  # USD per order; JLC 2026-12 order-form readings (oddstride JLC-PRICES.md). Confirm in the quote.
    extended_per_type=3.0,          # feeder loading, each Extended type (not Basic, not Preferred Extended)
    preferred_extended_per_type=0.0,  # Preferred Extended: no loading fee on Economic assembly
    setup=8.24, stencil=1.55,       # Economic assembly; Standard is about 25.75 + 8.27 (forced by 2 oz copper, OSP)
    joint=0.0017,                   # per solder joint
    bare_boards=None,               # optional: bare-board price for the order, from the price matrix
    min_assembled=2,                # JLC assembles at least 2 boards: one set still pays for two
)


def fetch(code, cache, pace=0.4):
    if code in cache:
        return cache[code]
    for attempt in range(3):
        try:
            req = urllib.request.Request(DETAIL + code, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
            d = json.load(urllib.request.urlopen(req, timeout=20)).get('data') or {}
            cache[code] = {k: d.get(k) for k in ('componentCode', 'componentModelEn', 'componentBrandEn', 'componentLibraryType',
                                                 'preferredComponentFlag', 'stockCount', 'prices', 'leastNumber', 'lossNumber',
                                                 'componentStatus', 'describe', 'componentSpecificationEn', 'dataManualUrl')}
            time.sleep(pace)
            return cache[code]
        except Exception as e:  # noqa: BLE001
            err = str(e); time.sleep(2 * (attempt + 1))
    cache[code] = {'error': err}
    return cache[code]


def mpn_match(ours, theirs):
    a, b = pcbmodel.norm(ours), pcbmodel.norm(theirs or '')
    if not a or not b:
        return None
    if a == b:
        return True
    k = min(len(a), len(b))
    if k >= 5 and (a.startswith(b) or b.startswith(a) or a[:max(5, k - 3)] == b[:max(5, k - 3)]):
        return None   # same base, different suffix (package, reel, grade): a person reads it
    return False


def unit_price(rec, qty):
    prices = rec.get('prices') or []
    best = None
    for p in prices:
        if p.get('startNumber', 0) <= qty and (best is None or p['startNumber'] >= best['startNumber']):
            best = p
    if best is None and prices:
        best = min(prices, key=lambda p: p.get('startNumber', 0))
    return best['productPrice'] if best else None


def klass(rec):
    t = rec.get('componentLibraryType')
    return 'Basic' if t == 'base' else 'Preferred' if rec.get('preferredComponentFlag') else 'Extended' if t == 'expand' else str(t)


def stock_verdict(stock, need):
    if stock is None:
        return 'FAIL', 'catalogue did not report stock'
    if stock < need:
        return 'FAIL', f'INSUFFICIENT STOCK: {stock} < {need} needed'
    if stock < 3 * need:
        return 'REVIEW', 'THIN STOCK: under 3 times planned need'
    return 'PASS', ''


def print_stock_ratios(rows, need_field):
    for row in rows:
        ratio = row.get('stock_ratio') or 'n/a'
        print(f"  {row['lcsc'] or '(no LCSC code)'} stock / need: "
              f"{row.get('stock', 'n/a')} / {row.get(need_field, 'n/a')} = {ratio} [{row['result']}]")


def check_system_supply(cfg, board_names, tag, cache, cache_path):
    """Sum assembly demand across all named boards for planned sets (counting boards_per_set and per-design attrition)."""
    plans = {b: cfg.planned_sets(b) for b in board_names}
    demand = defaultdict(lambda: dict(mpns=set(), per_board={}, total_need=0))
    inputs = {}
    fetched = 0
    rows, blocking = [], []
    for bn in board_names:
        board = cfg.load(bn)
        inputs[f'pcb:{bn}'] = board.path
        bcfg = cfg.boards[bn]
        fees = {**FEES, **(cfg.raw.get('fees') or {}), **(bcfg.get('fees') or {})}
        bps = int(bcfg.get('boards_per_set') or 1)
        built = max(plans[bn] * bps, fees.get('min_assembled') or 1)
        by_code = defaultdict(list)
        for p in board.parts.values():
            if p.fitted and p.assembled:
                by_code[(p.lcsc or '').strip()].append(p)
        for code, parts in by_code.items():
            if not re.fullmatch(r'C\d+', code):
                detail = f'{bn}: missing or invalid LCSC number for {", ".join(p.ref for p in parts)}'
                rows.append(dict(lcsc=code, boards=bn, result='FAIL', detail=detail))
                blocking.append(detail)
                continue
            was_cached = code in cache
            rec = fetch(code, cache)
            if not was_cached:
                fetched += 1
                if fetched % 20 == 0:
                    cache_path.write_text(json.dumps(cache, indent=0))
            need_here = max(built * len(parts) + (rec.get('lossNumber') or 0), rec.get('leastNumber') or 0)
            entry = demand[code]
            entry['mpns'].update(p.mpn for p in parts if p.mpn)
            entry['per_board'][bn] = f'{len(parts)}x{built}b={need_here}'
            entry['total_need'] += need_here
    cache_path.write_text(json.dumps(cache, indent=0))
    accepted = pcbmodel.load_accepted(cfg, '_system', 'supply')
    for code, entry in sorted(demand.items()):
        rec = cache.get(code) or {}
        st = rec.get('stockCount')
        need = entry['total_need']
        res, why = 'PASS', []
        if 'error' in rec or not rec.get('componentCode'):
            res = 'FAIL'; why.append(f"catalogue read failed: {rec.get('error', 'no record')}")
        elif rec.get('componentCode') != code or rec.get('componentStatus') not in (None, 'yes'):
            res = 'FAIL'; why.append('catalogue part code or order status is invalid')
        else:
            res, stock_note = stock_verdict(st, need)
            if stock_note:
                why.append(stock_note)
        if res == 'FAIL' and code in accepted:
            ev = accepted[code]
            # Insufficient stock for the planned quantity cannot be silently waived without an explicit shortfall/consign plan.
            if (st is not None and st >= need) or ev.lower().startswith(('shortfall:', 'consign:')):
                res = 'accepted'; why.append(f'judged: {ev}')
        row = dict(lcsc=code, mpn='/'.join(sorted(entry['mpns'])), klass=klass(rec) if 'error' not in rec else '',
                   boards='; '.join(f'{k}:{v}' for k, v in sorted(entry['per_board'].items())),
                   total_need=need, stock=st, stock_ratio='' if st is None else f'{st / need:.2f}x',
                   result=res, detail='; '.join(why))
        rows.append(row)
        if res == 'FAIL':
            blocking.append(f"{code} {row['mpn']} ({row['boards']}): {row['detail']}")
    counts = dict(Counter(r['result'] for r in rows))
    pcbmodel.write_result(cfg, '_system', 'supply' + tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts,
                               boards=board_names, planned_sets_by_board=plans,
                               read=datetime.datetime.now().isoformat(timespec='minutes')),
                          inputs)
    print(f"system supply ({', '.join(f'{b} {n} sets' for b, n in plans.items())}): {len(rows)} unique LCSC parts {counts}; {'FAIL' if blocking else 'PASS'}")
    print_stock_ratios(rows, 'total_need')
    for b in blocking[:40]:
        print('  ' + b[:250])
    sys.exit(1 if blocking else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('config'); ap.add_argument('board', nargs='?'); ap.add_argument('--pcb'); ap.add_argument('--tag', default='')
    ap.add_argument('--sets', default='1,2,5')
    ap.add_argument('--all', action='store_true', help='cross-board supply check summing demand across all boards')
    ap.add_argument('--boards', help='comma-separated board subset for --all')
    a = ap.parse_args()
    cfg = pcbmodel.Config(a.config)
    sets = [int(x) for x in a.sets.split(',')]
    cache_path = cfg.out / '_cache' / f'jlc-{datetime.date.today().isoformat()}.json'
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    if a.all:
        names = a.boards.split(',') if a.boards else list(cfg.boards)
        check_system_supply(cfg, names, a.tag, cache, cache_path)
        return
    if not a.board:
        ap.error('board is required unless --all is given')
    board = cfg.load(a.board, a.pcb)
    bcfg = cfg.boards[a.board]
    fees = {**FEES, **(cfg.raw.get('fees') or {}), **(bcfg.get('fees') or {})}
    bps = int(bcfg.get('boards_per_set') or 1)
    planned_sets = cfg.planned_sets(a.board)
    accepted = pcbmodel.load_accepted(cfg, a.board, 'bom')

    groups, hand, unpopulated = defaultdict(list), defaultdict(list), defaultdict(list)
    joints = 0
    for p in sorted(board.parts.values(), key=lambda p: p.ref):
        if not p.fitted:
            continue
        if p.assembled:
            # Include padless assembly footprints (e.g. socket headers sharing a module's holes) just as export_jlc.py does.
            groups[(p.lcsc or '').strip()].append(p)
            joints += sum(1 for q in p.pads if q.copper and q.number)
        elif p.hand_fit:
            hand[p.mpn or '(missing MPN)'].append(p.ref)
        elif p.pads and p.mpn and not p.ref.startswith(('TP', 'FID', 'H', 'MH')):
            unpopulated[p.mpn].append(p.ref)
    rows, blocking, fetched = [], [], 0
    planned_boards = max(planned_sets * bps, fees.get('min_assembled') or 1)
    for code, parts in sorted(groups.items()):
        refs = ' '.join(p.ref for p in parts)
        mpns = sorted({p.mpn for p in parts if p.mpn})
        if not re.fullmatch(r'C\d+', code):
            rows.append(dict(lcsc=code, mpn='/'.join(mpns), refs=refs, qty=len(parts), result='FAIL', detail='assembled part with no LCSC number'))
            continue
        was_cached = code in cache
        rec = fetch(code, cache)
        if not was_cached:
            fetched += 1
            if fetched % 20 == 0:
                cache_path.write_text(json.dumps(cache, indent=0))
        res, why, short_stock = 'PASS', [], False
        need = max(planned_boards * len(parts) + (rec.get('lossNumber') or 0), rec.get('leastNumber') or 0)
        st = rec.get('stockCount')
        if 'error' in rec or not rec.get('componentCode'):
            res = 'FAIL'; why.append(f"catalogue read failed: {rec.get('error', 'no record')}")
        else:
            unnamed = [p.ref for p in parts if not p.mpn]
            if unnamed:
                res = 'FAIL'; why.append(f'assembled part has no MPN: {", ".join(unnamed)}')
            elif len(mpns) > 1:
                res = 'FAIL'; why.append(f'one LCSC number, several MPNs {mpns}')
            else:
                m = mpn_match(mpns[0], rec['componentModelEn'])
                if m is False:
                    res = 'FAIL'; why.append(f"catalogue model '{rec['componentModelEn']}' is not {mpns[0]}")
                elif m is None and res == 'PASS':
                    res = 'REVIEW'; why.append(f"catalogue model '{rec['componentModelEn']}' vs {mpns[0]}: suffix differs")
            stock_status, stock_note = stock_verdict(st, need)
            if stock_note:
                why.append(stock_note)
            short_stock = st is not None and st < need
            if stock_status == 'FAIL' or (stock_status == 'REVIEW' and res == 'PASS'):
                res = stock_status
            if rec.get('componentStatus') not in (None, 'yes'):
                res = 'FAIL'; why.append(f"status {rec.get('componentStatus')}")
        key = code if code in accepted else next((p.ref for p in parts if p.ref in accepted), None)
        if res == 'FAIL' and key:
            ev = accepted[key]
            if not short_stock or ev.lower().startswith(('shortfall:', 'consign:')):
                res = 'accepted'; why.append(f'judged: {ev}')
        rows.append(dict(lcsc=code, mpn='/'.join(mpns), refs=refs, qty=len(parts), jlc_model=rec.get('componentModelEn', ''),
                         brand=rec.get('componentBrandEn', ''), klass=klass(rec) if 'error' not in rec else '',
                         need=need, stock=st, stock_ratio='' if st is None else f'{st / need:.2f}x',
                         result=res, detail='; '.join(why)))
    cache_path.write_text(json.dumps(cache, indent=0))

    # cost per set count: parts at the price break for the order quantity (JLC's minimum order and attrition
    # included), loading fees per Extended type and the fixed per-design fees, all divided by the sets built
    cost = {}
    for n in sets:
        parts_usd, ext_types, pref_types, missing = 0.0, 0, 0, []
        built = max(n * bps, fees.get('min_assembled') or 1)
        for r in rows:
            rec = cache.get(r['lcsc']) or {}
            if not rec.get('prices'):
                missing.append(r['lcsc']); continue
            q = max(built * r['qty'] + (rec.get('lossNumber') or 0), rec.get('leastNumber') or 0)
            up = unit_price(rec, q)
            if up is None:
                missing.append(r['lcsc']); continue
            parts_usd += q * up
            ext_types += r.get('klass') == 'Extended'; pref_types += r.get('klass') == 'Preferred'
        fixed = fees['setup'] + fees['stencil'] + ext_types * fees['extended_per_type'] + pref_types * fees['preferred_extended_per_type']
        bare = fees.get('bare_boards') or 0.0
        total = parts_usd + fixed + joints * built * fees['joint'] + bare
        cost[n] = dict(parts=round(parts_usd, 2), extended_types=ext_types, preferred_types=pref_types,
                       fixed_fees=round(fixed, 2), assembled=built, boards_per_set=bps,
                       joints=round(joints * built * fees['joint'], 2), bare_boards=bare,
                       order_total=round(total, 2), per_set=round(total / n, 2), per_board=round(total / built, 2),
                       priced_without=missing)
    for r in rows:
        for field in ('klass', 'stock', 'need', 'stock_ratio', 'jlc_model', 'brand'):
            r.setdefault(field, '')
    blocking = [f"{r['lcsc']} {r['mpn']} ({r['refs'][:60]}): {r['detail']}" for r in rows if r['result'] == 'FAIL']
    counts = dict(Counter(r['result'] for r in rows))
    classes = dict(Counter(r['klass'] for r in rows))
    pcbmodel.write_result(cfg, a.board, 'bom' + a.tag, rows,
                          dict(verdict='fail' if blocking else 'pass', blocking=blocking, counts=counts, classes=classes, cost=cost,
                               fees=fees, boards_per_set=bps, planned_sets=planned_sets,
                               unpopulated={k: v for k, v in sorted(unpopulated.items())},
                               hand_fit={k: v for k, v in sorted(hand.items())},
                               read=datetime.datetime.now().isoformat(timespec='minutes'),
                               note='stock and prices are a reading at this time; re-run on the order day'),
                          {'pcb': a.pcb or cfg.p(cfg.boards[a.board]['pcb'])})
    print(f"{a.board}: {len(rows)} assembled part types {classes}; {counts}; {'FAIL' if blocking else 'PASS'}")
    for n, c in cost.items():
        print(f"  {n} set(s) ({c['assembled']} boards): parts ${c['parts']}, fixed ${c['fixed_fees']} ({c['extended_types']} Extended types), "
              f"order ${c['order_total']} excl. bare boards{'' if not c['bare_boards'] else ' incl.'}; ${c['per_set']}/set (${c['per_board']}/board)")
    print_stock_ratios(rows, 'need')
    if hand:
        print(f"  hand-fit ({len(hand)} types): " + ', '.join(f"{k} x{len(v)}" for k, v in sorted(hand.items()))[:400])
    if unpopulated:
        print(f"  unpopulated ({len(unpopulated)} types without a hand-fit flag)")
    for b in blocking[:40]:
        print('  ' + b[:250])
    sys.exit(1 if blocking else 0)


if __name__ == '__main__':
    main()
