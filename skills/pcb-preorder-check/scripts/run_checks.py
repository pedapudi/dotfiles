#!/usr/bin/env python3
"""Run the whole pre-order check in order: export, per-board checks, cross-board connectors, coverage, gate.

Each check still runs alone and writes its own result; this only sequences them and prints one table.
Network checks (BOM stock and price; vendor footprints with --fetch) read public catalogue pages, paced.
DRC on a large board takes minutes: look at the machine load first.

usage: python3 run_checks.py <pcbcheck.json> [board ...] [--fetch] [--no-gate]
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    flags = [a for a in sys.argv[1:] if a.startswith('--')]
    cfg = args[0]
    sys.path.insert(0, str(HERE))
    import pcbmodel
    config = pcbmodel.Config(cfg)
    boards = args[1:] or list(config.boards)
    table = []

    def run(name, cmd):
        p = subprocess.run([sys.executable, str(HERE / cmd[0])] + cmd[1:], capture_output=True, text=True)
        first = (p.stdout.strip().splitlines() or [p.stderr.strip()[-200:]])[0]
        table.append((name, 'pass' if p.returncode == 0 else 'FAIL', first[:160]))
        print(f"{'pass' if p.returncode == 0 else 'FAIL':<5} {name:<24} {first[:150]}", flush=True)
        if p.returncode not in (0, 1):
            print(p.stderr[-1500:])
    for b in boards:
        run(f'{b} export', ['export_jlc.py', cfg, b, '--gerbers'])
        run(f'{b} orientation', ['check_orientation.py', cfg, b] + (['--fetch'] if '--fetch' in flags else []))
        run(f'{b} footprints', ['check_footprints.py', cfg, b, '--allow-stock'])
        run(f'{b} pins', ['check_pins.py', cfg, b])
        run(f'{b} bom', ['check_bom.py', cfg, b])
        run(f'{b} drc', ['check_drc.py', cfg, b])
        run(f'{b} current', ['check_current.py', cfg, b])
        run(f'{b} thermal', ['check_thermal.py', cfg, b])
    run('connectors', ['check_connectors.py', cfg] + (['--boards', ','.join(boards)] if args[1:] else []))
    run('system supply', ['check_bom.py', cfg, '--all'] + (['--boards', ','.join(boards)] if args[1:] else []))
    cov = subprocess.run([sys.executable, str(HERE / 'coverage.py'), cfg] + boards)
    failed = cov.returncode != 0 or any(status != 'pass' for _, status, _ in table)
    if '--no-gate' not in flags:
        from gate import REQUIRED, SYSTEM
        required = config.raw.get('required') or REQUIRED
        system = config.raw.get('required_system', SYSTEM)
        gate_inputs = {f'{b} {check}' for b in boards for check in ['export', *required]}
        gate_inputs.update('system supply' if item == 'supply' else item for item in system)
        incomplete = [name for name, status, _ in table if status != 'pass' and name in gate_inputs]
        if incomplete or cov.returncode != 0:
            print('GATE REFUSED: current run did not finish required checks successfully')
        else:
            gp = subprocess.run([sys.executable, str(HERE / 'gate.py'), cfg] + boards)
            failed = failed or gp.returncode != 0
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
