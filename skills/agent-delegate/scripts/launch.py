#!/usr/bin/env python3
"""Run claude, codex or agy with quota guarded: refuse if low or unreadable, log quota during the run, print before and after.

launch.py claude|codex|neon|helium [--also AGENT] [--min 10] [--log FILE] [--nested] -- <full claude, codex or agy command>
Output of the command goes where the caller redirects it; quota lines go to stderr and --log.
Exit: the command's own exit code, 73 not started because of quota, 74 bad arguments,
75 not started because the caller is itself a delegated agent (--nested allows it).
"""
import argparse, os, subprocess, sys
Q = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'quota.py')
BIN = {'claude': 'claude', 'codex': 'codex', 'neon': 'agy', 'helium': 'agy'}
argv = sys.argv[1:]
if '--' not in argv: print('launch.py: put the command after --', file=sys.stderr); sys.exit(74)
i = argv.index('--'); cmd = argv[i + 1:]
p = argparse.ArgumentParser(); p.add_argument('agent', choices=BIN); p.add_argument('--also', action='append', default=[])
p.add_argument('--min', type=float, default=10); p.add_argument('--log', default='quota.log')
p.add_argument('--nested', action='store_true')
a = p.parse_args(argv[:i])
if os.environ.get('AGENT_DELEGATED') and not a.nested:
    print('launch.py: this agent was itself delegated; it must not delegate further', file=sys.stderr); sys.exit(75)
if not cmd or os.path.basename(cmd[0]) != BIN[a.agent]:
    print(f'launch.py: {a.agent} needs a command starting with {BIN[a.agent]}', file=sys.stderr); sys.exit(74)
names = [a.agent] + a.also
log = open(a.log, 'a')
def say(t):
    print(t, file=sys.stderr, flush=True); print(t, file=log, flush=True)
def quota(m):
    r = subprocess.run([sys.executable, Q, *names, '--min', str(m)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode, (r.stdout + r.stderr).strip()
code, before = quota(a.min)
say('QUOTA BEFORE\n' + before)
if code != 0:
    say(f'NOT STARTED: quota below {a.min:g}% or unreadable'); sys.exit(73)
w = subprocess.Popen([sys.executable, Q, *names, '--watch', '--min', '10'], stdout=log, stderr=log, stdin=subprocess.DEVNULL)
try:
    rc = subprocess.run(cmd, env={**os.environ, 'AGENT_DELEGATED': '1'}).returncode
finally:
    w.terminate(); w.wait()
say('QUOTA AFTER\n' + quota(0)[1] + f'\nCOMMAND EXIT {rc}')
sys.exit(rc if rc >= 0 else 128 - rc)
