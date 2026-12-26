#!/usr/bin/env python3
"""Release gate: copies the order files out of staging only when every required check passed on these exact files.

For each board it requires a result from every check in the config's 'required' list (default below),
with verdict pass and every recorded input hash equal to the file on disk now. A result for an older
board, table, CPL or config is stale and refuses the release: a pass on different files is not evidence.
Tagged results (replays, probes: check.<tag>.json) never count. It also requires the sign-offs a script
cannot give (config 'signoff_required'), read from signoff.csv: board,item,by,date,evidence.

On success it copies the verified <out>/<board>/staging/ to
<out>/<board>/release-<date>/ with a MANIFEST.json of hashes and the results it relied on.
It never deletes or overwrites: a release folder that exists gets a numbered sibling.

usage: python3 gate.py <pcbcheck.json> [board ...]
"""
import datetime
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcbmodel  # noqa: E402

REQUIRED = ['orientation', 'footprints', 'pins', 'bom', 'drc', 'current', 'thermal']
SYSTEM = ['connectors', 'supply']
SIGNOFF = [
    'render-review',        # a person (or agent) looked at top, bottom and assembly renders for the faults scripts miss
    'independent-review',   # pin-by-pin review from review_context.py by a reviewer who did not design it; findings verified
]


def stale(res):
    bad = []
    for k, v in res.get('inputs', {}).items():
        p = Path(v['path'])
        if not p.exists():
            bad.append(f'{k} missing ({p})')
        elif pcbmodel.sha256(p) != v['sha256']:
            bad.append(f'{k} changed since the check ({p.name})')
    return bad


def check_staging(stage, board, pcb_sha):
    manifest = stage / 'export.json'
    try:
        exp = json.loads(manifest.read_text())
    except (OSError, ValueError):
        return {}, ['missing or invalid export.json (re-run export_jlc.py --gerbers)']
    if not isinstance(exp, dict) or not isinstance(exp.get('files'), dict) or not isinstance(exp.get('pcb'), dict):
        return {}, ['invalid export manifest structure']
    errors = []
    if exp.get('board') != board or (exp.get('pcb') or {}).get('sha256') != pcb_sha or not pcb_sha:
        errors.append('export belongs to a different board or revision')
    files = exp.get('files') or {}
    actual = {str(p.relative_to(stage)): p for p in stage.rglob('*') if p.is_file() and p != manifest}
    required = {f'{board}-bom.csv', f'{board}-cpl.csv'}
    gerbers = {name for name in actual if Path(name).parts[0] == 'gerbers'}
    edge = any(name.endswith('-Edge_Cuts.gbr') for name in gerbers)
    copper = any(name.endswith(('-F_Cu.gbr', '-B_Cu.gbr')) for name in gerbers)
    if exp.get('gerbers_exported') is not True or not edge or not copper:
        errors.append('Gerber export is incomplete (re-run export_jlc.py --gerbers)')
    if required - files.keys() or actual.keys() - (required | gerbers):
        errors.append('expected only the staged BOM, CPL and Gerber directory')
    if files.keys() != actual.keys():
        errors.append('staged files differ from export.json inventory')
    for rel in sorted(files.keys() & actual.keys()):
        if pcbmodel.sha256(actual[rel]) != files[rel]:
            errors.append(f'{rel} modified since export')
    return files, errors


def stock_age(res, max_age):
    if max_age is None:
        return []
    stamp = res.get('read')
    try:
        read = datetime.date.fromisoformat(stamp[:10])
    except (TypeError, ValueError):
        return [f'missing or invalid stock read date {stamp!r}']
    age = (datetime.date.today() - read).days
    if not 0 <= age <= int(max_age):
        return [f'stock read on {read} outside the last {max_age} day(s); re-run check_bom.py']
    return []


def input_hash(res, key):
    return res.get('inputs', {}).get(key, {}).get('sha256')


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    cfg = pcbmodel.Config(sys.argv[1])
    boards = sys.argv[2:] or list(cfg.boards)
    required = cfg.raw.get('required') or REQUIRED
    system = cfg.raw.get('required_system', SYSTEM)
    signoff_items = cfg.raw.get('signoff_required', SIGNOFF)
    max_bom_age = cfg.raw.get('max_bom_age_days', 1)
    signed = {}
    sp = cfg.table('signoff')
    if sp and sp.exists():
        import csv
        for r in csv.DictReader(open(sp, newline='', encoding='utf-8')):
            signed[(r['board'], r['item'])] = r
    ok, report, used, staged = True, [], {}, {}
    config_hash = pcbmodel.sha256(cfg.path)
    pcb_paths = {b: cfg.p(cfg.boards[b]['pcb']) for b in boards}
    board_hashes = {b: pcbmodel.sha256(p) if p.is_file() else '' for b, p in pcb_paths.items()}
    for chk in system:
        f = cfg.out / '_system' / f'{chk}.json'
        if not f.exists():
            ok = False; report.append(f'system {chk}: no result'); continue
        res = json.loads(f.read_text()); s = stale(res)
        if input_hash(res, 'config') != config_hash:
            s.append('check used a different configuration')
        covered = set(res.get('boards') or [])
        missing_b = [b for b in boards if b not in covered or not board_hashes[b]
                     or input_hash(res, f'pcb:{b}') != board_hashes[b]]
        if chk == 'supply':
            s += stock_age(res, max_bom_age)
            plans = res.get('planned_sets_by_board') or {}
            if any(plans.get(b) != cfg.planned_sets(b) for b in boards):
                s.append('system supply quantity differs from planned_sets')
        if chk == 'connectors':
            mates = cfg.table('mates')
            if mates and mates.is_file():
                import csv
                with mates.open(newline='', encoding='utf-8') as table:
                    for row in csv.DictReader(table):
                        pair = {row['board_a'], row['board_b']} - {'external'}
                        if pair.intersection(boards):
                            for mate in pair - set(boards):
                                path = cfg.p(cfg.boards.get(mate, {}).get('pcb'))
                                if (mate not in covered or not path or not path.is_file()
                                        or input_hash(res, f'pcb:{mate}') != pcbmodel.sha256(path)):
                                    s.append(f'mate to {mate} was not checked on the configured board')
        if res.get('verdict') != 'pass' or s or missing_b:
            ok = False
            msg = f"system {chk}: {res.get('verdict')}"
            if s:
                msg += f"; stale: {'; '.join(s)}"
            if missing_b:
                msg += f"; did not cover board(s): {', '.join(missing_b)}"
            report.append(msg)
        else:
            used['_system/' + chk] = f
    for b in boards:
        pcb_sha = board_hashes[b]
        staged[b], errors = check_staging(cfg.out / b / 'staging', b, pcb_sha)
        for err in errors:
            ok = False
            report.append(f'{b} staging: {err}')
        for chk in required:
            f = cfg.out / b / f'{chk}.json'
            if not f.exists():
                ok = False; report.append(f'{b} {chk}: no result'); continue
            res = json.loads(f.read_text()); s = stale(res)
            if input_hash(res, 'config') != config_hash:
                s.append('check used a different configuration')
            if chk == 'bom':
                s += stock_age(res, max_bom_age)
                if res.get('planned_sets') != cfg.planned_sets(b):
                    s.append('BOM quantity differs from planned_sets')
            if not pcb_sha or input_hash(res, 'pcb') != pcb_sha:
                s.append('check was run on a different board or revision')
            if chk == 'orientation':
                for key in ('bom', 'cpl'):
                    expected = staged[b].get(f'{b}-{key}.csv')
                    if not expected or input_hash(res, key) != expected:
                        s.append(f'staged {key.upper()} differs from the file orientation checked')
            if chk == 'drc':
                current = {f'drc:{p.name}' for p in pcbmodel.drc_companions(pcb_paths[b])}
                recorded = {k for k in res.get('inputs', {}) if k.startswith('drc:')}
                if current != recorded:
                    s.append('KiCad project, rule, schematic or library inventory changed')
            if res.get('verdict') != 'pass':
                ok = False; report.append(f"{b} {chk}: {res.get('verdict')}: {'; '.join(res.get('blocking', []))[:300]}")
            elif s:
                ok = False; report.append(f"{b} {chk}: stale: {'; '.join(s)}")
            else:
                used[f'{b}/{chk}'] = f
        for item in signoff_items:
            row = signed.get((b, item))
            if not row:
                ok = False; report.append(f'{b}: no sign-off for {item} (signoff.csv: board,item,by,date,evidence[,pcb_sha256])')
            elif not (row.get('by') or '').strip() or not (row.get('date') or '').strip() or not (row.get('evidence') or '').strip():
                ok = False; report.append(f'{b}: incomplete sign-off for {item} (by, date and evidence are required)')
            elif (row.get('pcb_sha256') or '').strip():
                want = row['pcb_sha256'].strip().lower()
                if len(want) < 8 or not pcb_sha.startswith(want):
                    ok = False; report.append(f'{b}: sign-off for {item} was for board {want}, current board is {pcb_sha[:12]}')
    if not ok:
        print('GATE REFUSED')
        for r in report:
            print('  ' + r)
        sys.exit(1)
    day = datetime.date.today().isoformat()
    for b in boards:
        src = cfg.out / b / 'staging'
        dst = cfg.out / b / f'release-{day}'
        n = 1
        while dst.exists():
            n += 1; dst = cfg.out / b / f'release-{day}-{n}'
        pending = Path(tempfile.mkdtemp(prefix='.release-', dir=dst.parent))
        shutil.copytree(src, pending, dirs_exist_ok=True)
        files, errors = check_staging(pending, b, board_hashes[b])
        if files != staged[b] or errors:
            sys.exit(f'{b} staging changed during release; run gate.py again')
        man = dict(board=b, released=datetime.datetime.now().isoformat(timespec='seconds'),
                   files={str(p.relative_to(pending)): pcbmodel.sha256(p) for p in sorted(pending.rglob('*')) if p.is_file()},
                   checks={k: json.loads(Path(v).read_text()).get('inputs') for k, v in used.items() if k.startswith(b + '/') or k.startswith('_system/')},
                   signoff={i: signed[(b, i)] for i in signoff_items})
        (pending / 'MANIFEST.json').write_text(json.dumps(man, indent=1))
        pending.rename(dst)
        print(f'{b}: released to {dst}')


if __name__ == '__main__':
    main()
