#!/usr/bin/env python3
"""List what holds a sliced part on the plate: its first-layer islands, and each outward corner with no brim beside it.

first_layer.py FILE [--reach 1.5] [--turn 50]
FILE is a sliced .3mf, .gcode.3mf or .gcode from Bambu Studio, OrcaSlicer or PrusaSlicer.
A corner counts as held when a brim line runs within --reach mm of it. --turn is the smallest change of direction, in
degrees over 6 mm of outline, that counts as a corner. Every hole and island is read from the toolpath, so ends beside
a groove inside the outline are found too. It shows where the slicer put plastic, not how well it will stick.
Exit: 0 every corner is held, 1 some are not, 2 the file could not be read.
"""
import argparse, math, re, sys, zipfile


def gcode(path):
    if not zipfile.is_zipfile(path): return open(path, errors="replace").read()
    with zipfile.ZipFile(path) as z:
        plates = sorted(n for n in z.namelist() if n.endswith(".gcode"))
        if not plates: sys.exit("No G-code in this file. Slice it first.")
        if len(plates) > 1: print(f"{len(plates)} plates in this file. Reading {plates[0]}.")
        return z.read(plates[0]).decode(errors="replace")


def arc(x, y, nx, ny, i, j, clockwise):
    """Points along a G2 or G3 arc, about 0.5 mm apart."""
    cx, cy, r = x + i, y + j, math.hypot(i, j)
    a, b = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
    sweep = (a - b if clockwise else b - a) % math.tau or math.tau
    n = max(1, math.ceil(r * sweep / 0.5)); s = -sweep if clockwise else sweep
    return [(cx + r * math.cos(a + s * k / n), cy + r * math.sin(a + s * k / n)) for k in range(1, n)] + [(nx, ny)]


def first_layer(text):
    """Extruded paths of the first layer, as {feature: [list of points]}."""
    paths, feature, layers, x, y, e, relative, end = {}, "", 0, 0.0, 0.0, 0.0, False, None
    for line in text.splitlines():
        if re.match(r"; ?(CHANGE_LAYER|LAYER_CHANGE)", line):
            layers += 1
            if layers > 1: break
        elif m := re.match(r"; ?(?:FEATURE|TYPE): ?(.+)", line): feature = m[1].strip().lower(); end = None
        elif line.startswith("M83"): relative = True
        elif line.startswith("M82"): relative = False
        elif line.startswith("G92"):
            if m := re.search(r"E(-?[\d.]+)", line): e = float(m[1])
        elif m := re.match(r"G0*([0-3])(?= )", line):
            p = {k: float(v) for k, v in re.findall(r"([XYEIJ])(-?\d*\.?\d+)", line.split(";")[0])}
            nx, ny = p.get("X", x), p.get("Y", y)
            push = p.get("E", 0 if relative else e) - (0 if relative else e)
            if not relative: e = p.get("E", e)
            if layers and push > 0 and ("X" in p or "Y" in p):
                run = arc(x, y, nx, ny, p.get("I", 0), p.get("J", 0), m[1] == "2") if m[1] in "23" else [(nx, ny)]
                if end != (x, y): paths.setdefault(feature, []).append([(x, y)])
                paths[feature][-1] += run; end = (nx, ny)
            x, y = nx, ny
    if not layers: sys.exit("No layer marks found in this G-code.")
    return paths


def distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; d = dx * dx + dy * dy
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d)) if d else 0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def area(loop): return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1])) / 2


def inside(p, loop):
    return sum((a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]
               for a, b in zip(loop, loop[1:] + loop[:1])) % 2


def corners(loop, least, step=0.25, arm=3.0):
    """Outward corners of an anticlockwise loop: (point, turn in degrees) at each local peak of the turn."""
    pts = []
    for a, b in zip(loop, loop[1:] + loop[:1]):
        n = max(1, round(math.dist(a, b) / step)); pts += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    n, k = len(pts), round(arm / step)
    if n < 4 * k: return [(pts[0], 360.0)]  # an island a few millimetres across is all corner
    def turn(i):
        a, p, b = pts[i - k], pts[i], pts[(i + k) % n]; u, v = (p[0] - a[0], p[1] - a[1]), (b[0] - p[0], b[1] - p[1])
        return math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))
    t = [turn(i) for i in range(n)]
    return [(pts[i], t[i]) for i in range(n) if t[i] >= least and t[i] == max(t[(i + q) % n] for q in range(-k, k + 1)) and t[i] > max(t[i - q] for q in range(1, k + 1))]


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file"); a.add_argument("--reach", type=float, default=1.5); a.add_argument("--turn", type=float, default=50); a = a.parse_args()
    paths = first_layer(gcode(a.file))
    loops = [p[:-1] if p[0] == p[-1] else p for k, v in paths.items() if k in ("outer wall", "external perimeter") for p in v]
    loops = [p for p in loops if len(p) > 2 and math.dist(p[0], p[-1]) < 2 + max(math.dist(q, r) for q, r in zip(p, p[1:]))]
    if not loops: print("No closed outer wall on the first layer. Features found: " + ", ".join(sorted(paths))); sys.exit(2)
    brim = [s for k, v in paths.items() if "brim" in k for p in v for s in zip(p, p[1:])]
    islands = [p if area(p) > 0 else p[::-1] for p in loops if not sum(inside(p[0], q) for q in loops if q is not p) % 2]
    print(f"{len(islands)} island(s) on the first layer. Brim: {'yes' if brim else 'NONE'}.")
    loose = 0
    for n, p in enumerate(sorted(islands, key=area, reverse=True), 1):
        xs, ys = [q[0] for q in p], [q[1] for q in p]; c = corners(p, a.turn)
        free = [q for q, _ in c if min((distance(q, *s) for s in brim), default=math.inf) > a.reach]; loose += len(free)
        print(f"Island {n}: {max(xs) - min(xs):.0f} x {max(ys) - min(ys):.0f} mm at x {min(xs):.0f}, y {min(ys):.0f}. {len(c)} outward corners, {len(free)} without brim"
              + (": " + ", ".join(f"({x:.0f}, {y:.0f})" for x, y in free) if free else "") + ".")
    sys.exit(1 if loose else 0)
