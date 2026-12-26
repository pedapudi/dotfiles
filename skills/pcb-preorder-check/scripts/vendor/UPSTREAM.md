# Vendored: jlcfootprint

`jlcfootprint/` is an unmodified copy of the `jlcfootprint` package from
Bouni/kicad-jlcpcb-tools (https://github.com/Bouni/kicad-jlcpcb-tools), MIT licence
(`jlcfootprint/LICENSE`, copyright (c) 2022 bouni).

- Upstream commit: `ca57947cf6e534d6b3b115c3fc5172b39b1e815f` (main, 2026-11-27), path `jlcfootprint/`.
- Verified identical: every `.py` file's git blob hash equals upstream's at that commit (checked 2026-12-09).
- What it is used for here: reading JLC's EasyEDA footprint and symbol records (pads, pin labels,
  "+" marks, body outline) and pairing them with KiCad pads (`resolve_record`).
- Dependencies: Python 3.9+ standard library; `requests` only if you let it fetch
  (`easyeda_client`). The scripts in this skill fetch with `urllib` instead.

To update: copy `jlcfootprint/` from a newer upstream commit, keep `LICENSE`, record the commit
here, and rerun `scripts/selftest.py` and the fault replays in `references/replays.md`.
