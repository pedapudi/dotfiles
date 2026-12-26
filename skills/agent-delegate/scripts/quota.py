#!/usr/bin/env python3
"""Show how much quota is left for Claude, Codex and Gemini (Neon or Helium, via agy). Makes no model calls.
neon and helium read the same pool: all Gemini models in agy share one 5-hour and one weekly window.

quota.py [claude|codex|neon|helium ...] [--min PERCENT]          check once
quota.py ... --watch [--min PERCENT] [--every SECONDS]    for the Monitor tool: prints the start value,
                                                          each 10-point drop, crossing --min, and read failures
Exit: 0 fine, 3 a window is below --min, 4 could not read a window.
"""
import argparse, json, queue, re, subprocess, sys, threading, time
from datetime import datetime

def when(t):
    if isinstance(t, (int, float)): return datetime.fromtimestamp(t).astimezone().strftime('%b %d %H:%M')
    return datetime.fromisoformat(t.replace('Z', '+00:00')).astimezone().strftime('%b %d %H:%M')

def span(m):
    return 'weekly' if m == 10080 else f'{m // 60}h' if m % 60 == 0 else f'{m}m'

def run(cmd):
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60).stdout

def claude():
    text = json.loads(run(['claude', '-p', '/usage', '--output-format', 'json', '--no-session-persistence']))['result']
    rows = re.findall(r'^(Current [^:\n]+): (\d+(?:\.\d+)?)% used(?: · resets (.+))?$', text, re.M)
    return [(n.replace('Current ', ''), 100 - float(u), r or '?') for n, u, r in rows]

def neon():
    groups = json.loads(run(['agy', 'usage', '--json']))['command']['data']['groups']
    # 'Claude and GPT models' is a separate pool and is deliberately ignored.
    return [(b['window'], b['remaining_fraction'] * 100, when(b['reset_time']))
            for g in groups if g['name'] == 'Gemini Models' for b in g['buckets']]

def codex():
    p = subprocess.Popen(['codex', 'app-server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(l) for l in p.stdout], daemon=True).start()
    def send(o): p.stdin.write(json.dumps(o) + '\n'); p.stdin.flush()
    def reply(i):
        end = time.time() + 30
        while time.time() < end:
            m = json.loads(lines.get(timeout=30))
            if m.get('id') == i: return m['result']
        raise TimeoutError('codex app-server')
    try:
        send({'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'quota', 'version': '1'}}}); reply(1)
        send({'method': 'initialized'}); send({'id': 2, 'method': 'account/rateLimits/read'})
        r = reply(2)
    finally:
        p.terminate()
    limits = r.get('rateLimitsByLimitId') or {'codex': r['rateLimits']}
    return [(('' if k == 'codex' else k + ' ') + span(w['windowDurationMins']), 100 - w['usedPercent'], when(w['resetsAt']))
            for k, l in limits.items() for w in (l.get('primary'), l.get('secondary')) if w]

READ = {'claude': claude, 'codex': codex, 'neon': neon, 'helium': neon}

def check(names):
    out = []
    for n in names:
        try:
            rows = READ[n]()
            # The Gemini pool must show its 5-hour window, or the reading is not usable.
            if not rows or (n in ('neon', 'helium') and not any(r[0] == '5h' for r in rows)): raise ValueError('expected window missing')
            out += [(n, *r) for r in rows]
        except Exception as e:
            out.append((n, 'UNREADABLE', None, repr(e)))
    return out

def show(r): return f'{r[0]} {r[1]}: {r[2]:.1f}% left, resets {r[3]}' if r[2] is not None else f'{r[0]} UNREADABLE: {r[3]}'

a = argparse.ArgumentParser(); a.add_argument('who', nargs='*'); a.add_argument('--min', type=float, default=0)
a.add_argument('--watch', action='store_true'); a.add_argument('--every', type=int, default=90); a = a.parse_args()
who = a.who or ['claude', 'codex', 'neon']  # helium would repeat the neon pool
if set(who) - set(READ): sys.exit('unknown: ' + ', '.join(set(who) - set(READ)))
last, bad = {}, set()
while True:
    rows = check(who)
    for r in rows:
        k = r[:2]
        if r[2] is None:
            if not a.watch or k not in bad: print(show(r), flush=True)
            bad.add(k); continue
        bad.discard((r[0], 'UNREADABLE'))
        low = r[2] < a.min
        if not a.watch or k not in last or last[k][0] - r[2] >= 10 or low != last[k][1]:
            print(show(r) + ('  << BELOW MINIMUM' if low else ''), flush=True); last[k] = (r[2], low)
    if not a.watch:
        sys.exit(4 if any(r[2] is None for r in rows) else 3 if any(r[2] < a.min for r in rows) else 0)
    time.sleep(a.every)
