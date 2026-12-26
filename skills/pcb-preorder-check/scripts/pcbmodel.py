"""Shared board model for the pre-order checks: a KiCad 9 board read from its file, without pcbnew.

Why a separate reader: a check of the design is evidence only if it does not share the design's
own code paths. This module reads the .kicad_pcb text directly (footprints, pads, nets, pin
functions, fab outlines, tracks, vias, zones, board edge) so a fault in a project's generator or
export cannot also hide in the check. `selftest.py` compares it with KiCad's own pcbnew where that
is installed.

Frames: KiCad board millimetres, Y down. A footprint's children are stored in its own frame
(unrotated); a pad's `at` angle in the board file is absolute (footprint angle included).
A footprint angle is counter-clockwise on screen.

Configuration (pcbcheck.json, paths relative to the file) is described in references/config.md.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / 'vendor'

# ---------------------------------------------------------------------------
# S-expressions
# ---------------------------------------------------------------------------
_TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse_sexp(text: str):
    stack = [[]]
    for m in _TOK.finditer(text):
        t = m.group(0)
        if t == '(':
            stack.append([])
        elif t == ')':
            node = stack.pop()
            stack[-1].append(node)
        elif t[0] == '"':
            stack[-1].append(t[1:-1].replace('\\"', '"').replace('\\\\', '\\'))
        else:
            stack[-1].append(t)
    return stack[0][0]


def child(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def children(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def num(node, i=1, default=0.0):
    try:
        return float(node[i])
    except (TypeError, IndexError, ValueError):
        return default


def sha256(path) -> str:
    """File hash; for a folder (a pins table folder), the hash of its files' names and hashes."""
    path = Path(path)
    h = hashlib.sha256()
    if path.is_dir():
        for f in sorted(x for x in path.rglob('*') if x.is_file() and '__pycache__' not in x.parts):
            h.update(f'{f.relative_to(path)}\0{sha256(f)}\n'.encode())
        return h.hexdigest()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def config_inputs(cfg, board=None):
    """Every file the config points at (tables, caches, the board's own files) plus the config itself. Each
    result records their hashes, so editing any table makes every earlier result stale at the gate:
    over-strict by design, because a stale pass is the failure the gate exists to stop."""
    out = {'config': cfg.path}
    for k, v in cfg.raw.items():
        if isinstance(v, str) and k != 'out' and cfg.p(v) and cfg.p(v).exists():
            out[f'cfg:{k}'] = cfg.p(v)
    names = [board] if board and board in cfg.boards else []
    for n in names:
        for k, v in cfg.boards[n].items():
            v = v.get('path') if isinstance(v, dict) else v
            if isinstance(v, str) and cfg.p(v) and cfg.p(v).exists():
                out[f'{n}:{k}'] = cfg.p(v)
    return out


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
def rot_local_to_board(lx, ly, deg):
    """A footprint-local vector turned by the footprint angle (KiCad: CCW on screen, Y down)."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return lx * c + ly * s, -lx * s + ly * c


def rot_board_to_local(dx, dy, deg):
    return rot_local_to_board(dx, dy, -deg)


def point_in_poly(x, y, pts):
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


@dataclass
class Pad:
    number: str
    kind: str            # smd | thru_hole | np_thru_hole | connect
    shape: str           # rect | roundrect | oval | circle | trapezoid | custom | chamfered_rect
    lx: float            # footprint-local centre, mm
    ly: float
    angle: float         # absolute angle in the board file, deg
    w: float
    h: float
    rratio: float = 0.0
    drill: tuple = ()
    drill_offset: tuple = (0.0, 0.0)
    layers: tuple = ()
    net: str = ''
    pinfunction: str = ''
    pintype: str = ''
    anchor: str = 'rect'  # custom pads: anchor shape
    prims: list = field(default_factory=list)  # custom pads: ('poly', pts) | ('circle', cx, cy, r) | ('seg', a, b, w)

    @property
    def copper(self) -> bool:
        return self.kind != 'np_thru_hole' and any(str(l).endswith('.Cu') or l == '*.Cu' for l in self.layers)

    def contains_padframe(self, u, v, tol=0.0) -> bool:
        """Point (u, v) in the pad's own frame (centre at 0, pad angle removed)."""
        w, h = self.w / 2 + tol, self.h / 2 + tol
        shape = self.anchor if self.shape == 'custom' else self.shape
        hit = False
        if shape == 'circle':
            hit = math.hypot(u, v) <= self.w / 2 + tol
        elif shape == 'oval':
            r = min(self.w, self.h) / 2
            if self.w >= self.h:
                hit = _seg_dist(u, v, -(self.w / 2 - r), 0, self.w / 2 - r, 0) <= r + tol
            else:
                hit = _seg_dist(u, v, 0, -(self.h / 2 - r), 0, self.h / 2 - r) <= r + tol
        elif shape == 'roundrect' and self.rratio > 0:
            r = self.rratio * min(self.w, self.h)
            if abs(u) <= w and abs(v) <= h:
                cx, cy = max(abs(u) - (self.w / 2 - r), 0), max(abs(v) - (self.h / 2 - r), 0)
                hit = math.hypot(cx, cy) <= r + tol
        else:   # rect, trapezoid and chamfered rect taken as their bounding rectangle
            hit = abs(u) <= w and abs(v) <= h
        if hit or self.shape != 'custom':
            return hit
        for p in self.prims:
            if p[0] == 'poly' and point_in_poly(u, v, p[1]):
                return True
            if p[0] == 'circle' and math.hypot(u - p[1], v - p[2]) <= p[3] + tol:
                return True
            if p[0] == 'seg' and _seg_dist(u, v, *p[1], *p[2]) <= p[3] / 2 + tol:
                return True
        return False


@dataclass
class Part:
    ref: str
    value: str
    fpid: str
    x: float
    y: float
    rot: float
    side: str                 # top | bottom
    fields: dict
    attrs: set
    pads: list
    fab: dict                 # layer -> (xmin, ymin, xmax, ymax) local
    descr: str = ''
    sheet: str = ''
    mpn: str = ''
    lcsc: str = ''
    assembled: bool = True    # placed by the assembler (in BOM/CPL)
    fitted: bool = True       # a real part footprint (checked physically), DNP included
    subsystem: str = ''
    notes: str = ''
    overlay: dict = field(default_factory=dict)
    hand_fit: bool = False    # explicitly fitted by hand, outside assembler BOM/CPL

    @property
    def fpname(self):
        return self.fpid.split(':', 1)[-1]

    def to_board(self, lx, ly):
        dx, dy = rot_local_to_board(lx, ly, self.rot)
        return self.x + dx, self.y + dy

    def to_local(self, X, Y):
        return rot_board_to_local(X - self.x, Y - self.y, self.rot)

    def pad_xy(self, p: Pad):
        return self.to_board(p.lx, p.ly)

    def pads_at(self, X, Y, tol=0.0):
        """Copper pads of this part whose real shape contains the board point (X, Y)."""
        out = []
        for p in self.pads:
            if not p.copper or not p.number:
                continue
            px, py = self.pad_xy(p)
            # pad frame: undo the pad's absolute angle (same CCW-on-screen convention)
            u, v = rot_board_to_local(X - px, Y - py, p.angle)
            if p.contains_padframe(u, v, tol):
                out.append(p)
        return out

    def fab_centre_local(self):
        box = self.fab.get('F.Fab' if self.side == 'top' else 'B.Fab')
        if not box:
            return None
        return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

    def fab_centre_board(self):
        c = self.fab_centre_local()
        return None if c is None else self.to_board(*c)


def _bbox_add(box, pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if not xs:
        return box
    b = (min(xs), min(ys), max(xs), max(ys))
    if box is None:
        return b
    return (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))


def _arc_points(s, m, e, n=24):
    """Points along a three-point arc (for bounding boxes)."""
    (x1, y1), (x2, y2), (x3, y3) = s, m, e
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return [s, m, e]
    ux = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / d
    uy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    a1, a2, a3 = (math.atan2(p[1] - uy, p[0] - ux) for p in (s, m, e))
    # sweep from a1 to a3 through a2
    def norm(a): return a % (2 * math.pi)
    ccw = norm(a2 - a1) < norm(a3 - a1)
    sweep = norm(a3 - a1) if ccw else -norm(a1 - a3)
    return [(ux + r * math.cos(a1 + sweep * i / n), uy + r * math.sin(a1 + sweep * i / n)) for i in range(n + 1)]


def _graphic_points(g):
    tag = g[0]
    if tag in ('fp_line', 'gr_line'):
        return [(num(child(g, 'start'), 1), num(child(g, 'start'), 2)), (num(child(g, 'end'), 1), num(child(g, 'end'), 2))]
    if tag in ('fp_rect', 'gr_rect'):
        s, e = child(g, 'start'), child(g, 'end')
        return [(num(s, 1), num(s, 2)), (num(e, 1), num(e, 2))]
    if tag in ('fp_circle', 'gr_circle'):
        c, e = child(g, 'center'), child(g, 'end')
        cx, cy = num(c, 1), num(c, 2)
        r = math.hypot(num(e, 1) - cx, num(e, 2) - cy)
        return [(cx - r, cy - r), (cx + r, cy + r)]
    if tag in ('fp_arc', 'gr_arc'):
        s, m, e = child(g, 'start'), child(g, 'mid'), child(g, 'end')
        if m is None:
            return [(num(s, 1), num(s, 2)), (num(e, 1), num(e, 2))]
        return _arc_points((num(s, 1), num(s, 2)), (num(m, 1), num(m, 2)), (num(e, 1), num(e, 2)))
    if tag in ('fp_poly', 'gr_poly'):
        pts = child(g, 'pts') or []
        return [(num(p, 1), num(p, 2)) for p in pts[1:] if isinstance(p, list) and p[0] == 'xy']
    return []


def _layer_of(g):
    l = child(g, 'layer')
    return l[1] if l else ''


def _parse_pad(p):
    at = child(p, 'at')
    sz = child(p, 'size')
    dr = child(p, 'drill')
    drill = ()
    if dr:
        vals = [v for v in dr[1:] if not isinstance(v, list) and v != 'oval']
        drill = tuple(float(v) for v in vals)
    offset = child(dr, 'offset') if dr else None
    netn = child(p, 'net')
    net = ''
    if netn:
        net = netn[2] if len(netn) > 2 else (netn[1] if not re.fullmatch(r'\d+', str(netn[1])) else '')
    pad = Pad(number=str(p[1]), kind=str(p[2]), shape=str(p[3]), lx=num(at, 1), ly=num(at, 2), angle=num(at, 3),
              w=num(sz, 1), h=num(sz, 2), rratio=num(child(p, 'roundrect_rratio') or [0, 0], 1), drill=drill,
              drill_offset=(num(offset, 1), num(offset, 2)),
              layers=tuple((child(p, 'layers') or ['layers'])[1:]), net=net,
              pinfunction=(child(p, 'pinfunction') or [0, ''])[1], pintype=(child(p, 'pintype') or [0, ''])[1])
    if pad.shape == 'custom':
        opts = child(p, 'options')
        anc = child(opts, 'anchor') if opts else None
        pad.anchor = anc[1] if anc else 'rect'
        for g in (child(p, 'primitives') or [])[1:]:
            if not isinstance(g, list):
                continue
            wd = num(child(g, 'width') or [0, 0], 1)
            if g[0] == 'gr_poly':
                pad.prims.append(('poly', _graphic_points(g)))
            elif g[0] == 'gr_rect':
                (x0, y0), (x1, y1) = _graphic_points(g)
                pad.prims.append(('poly', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
            elif g[0] == 'gr_circle':
                c, e = child(g, 'center'), child(g, 'end')
                pad.prims.append(('circle', num(c, 1), num(c, 2), math.hypot(num(e, 1) - num(c, 1), num(e, 2) - num(c, 2)) + wd / 2))
            elif g[0] == 'gr_line':
                a, b = _graphic_points(g)
                pad.prims.append(('seg', a, b, wd))
    return pad


# ---------------------------------------------------------------------------
# Board
# ---------------------------------------------------------------------------
@dataclass
class Board:
    name: str
    path: Path
    parts: dict
    edge: tuple            # (xmin, ymin, xmax, ymax) of Edge.Cuts
    tracks: list           # (net, layer, width, (x1, y1), (x2, y2))
    vias: list             # (net, x, y, size, drill)
    zone_nets: dict        # net -> set(layers)
    copper_layers: list
    nets_csv: dict = field(default_factory=dict)     # net -> row of the voltage/current table
    cfg: dict = field(default_factory=dict)

    def net_pads(self):
        out = {}
        for p in self.parts.values():
            for q in p.pads:
                if q.net:
                    out.setdefault(q.net, []).append((p, q))
        return out


def read_board(path, name=None, fields=None):
    """Parse a .kicad_pcb into a Board. `fields` maps mpn/lcsc to lists of footprint property names."""
    path = Path(path)
    tree = parse_sexp(path.read_text(encoding='utf-8'))
    fields = fields or {}
    mpn_names = [n.casefold() for n in fields.get('mpn', ['MPN', 'Manufacturer Part Number', 'Manufacturer_Part_Number',
                                                          'MFR.Part #', 'Mfr. Part #', 'MFN', 'Part Number', 'PN'])]
    lcsc_names = [n.casefold() for n in fields.get('lcsc', ['LCSC', 'LCSC Part', 'LCSC Part #', 'LCSC#', 'JLCPCB Part #', 'JLC'])]
    parts = {}
    for fp in children(tree, 'footprint'):
        props = {}
        for pr in children(fp, 'property'):
            if len(pr) > 2 and isinstance(pr[1], str):
                props[pr[1]] = pr[2] if isinstance(pr[2], str) else ''
        ref = props.get('Reference', '')
        at = child(fp, 'at')
        attr = child(fp, 'attr')
        attrs = set(str(a) for a in (attr or [])[1:])
        if child(fp, 'dnp') and child(fp, 'dnp')[1:2] == ['yes']:
            attrs.add('dnp')
        fab = {}
        for g in fp:
            if isinstance(g, list) and g and g[0] in ('fp_line', 'fp_rect', 'fp_circle', 'fp_arc', 'fp_poly'):
                lay = _layer_of(g)
                if lay in ('F.Fab', 'B.Fab', 'F.CrtYd', 'B.CrtYd', 'F.SilkS', 'B.SilkS'):
                    fab[lay] = _bbox_add(fab.get(lay), _graphic_points(g))
        lay = child(fp, 'layer')
        def pick(names):
            for k, v in props.items():
                if k.casefold() in names and v.strip():
                    return v.strip()
            return ''
        part = Part(ref=ref, value=props.get('Value', ''), fpid=str(fp[1]), x=num(at, 1), y=num(at, 2), rot=num(at, 3),
                    side='bottom' if lay and lay[1] == 'B.Cu' else 'top', fields=props, attrs=attrs,
                    pads=[_parse_pad(p) for p in children(fp, 'pad')], fab=fab,
                    descr=(child(fp, 'descr') or [0, ''])[1], sheet=(child(fp, 'sheetname') or [0, ''])[1],
                    mpn=pick(mpn_names), lcsc=pick(lcsc_names).upper())
        # Physical checks (pins, footprints, polarity) cover DNP parts too: hand-fitted parts are often marked
        # DNP so the assembler skips them, and an unfitted footprint may be fitted later.
        part.fitted = 'board_only' not in attrs
        part.assembled = part.fitted and 'dnp' not in attrs and 'exclude_from_bom' not in attrs \
            and 'exclude_from_pos_files' not in attrs and bool(re.fullmatch(r'C\d+', part.lcsc))
        part.subsystem = props.get('Subsystem', '') or part.sheet
        if ref:
            parts[ref] = part
    edge = None
    for g in tree:
        if isinstance(g, list) and g and g[0] in ('gr_line', 'gr_rect', 'gr_arc', 'gr_circle', 'gr_poly') and _layer_of(g) == 'Edge.Cuts':
            edge = _bbox_add(edge, _graphic_points(g))
    for fp in children(tree, 'footprint'):   # outlines drawn inside footprints
        at = child(fp, 'at')
        for g in fp:
            if isinstance(g, list) and g and g[0].startswith('fp_') and _layer_of(g) == 'Edge.Cuts':
                pts = [(num(at, 1) + d[0], num(at, 2) + d[1]) for d in
                       (rot_local_to_board(x, y, num(at, 3)) for x, y in _graphic_points(g))]
                edge = _bbox_add(edge, pts)
    netnames = {}
    for n in children(tree, 'net'):
        if len(n) > 2:
            netnames[str(n[1])] = n[2]
    def netof(node):
        n = child(node, 'net')
        if not n:
            return ''
        return netnames.get(str(n[1]), n[1]) if len(n) == 2 else n[2]
    tracks, vias = [], []
    for s in children(tree, 'segment') + children(tree, 'arc'):
        tracks.append((netof(s), _layer_of(s), num(child(s, 'width'), 1),
                       (num(child(s, 'start'), 1), num(child(s, 'start'), 2)), (num(child(s, 'end'), 1), num(child(s, 'end'), 2))))
    for v in children(tree, 'via'):
        vias.append((netof(v), num(child(v, 'at'), 1), num(child(v, 'at'), 2), num(child(v, 'size'), 1), num(child(v, 'drill'), 1)))
    zone_nets = {}
    for z in children(tree, 'zone'):
        nn = child(z, 'net_name')
        net = nn[1] if nn and len(nn) > 1 else netof(z)
        layers = (child(z, 'layers') or child(z, 'layer') or ['', ''])[1:]
        if net and children(z, 'filled_polygon'):
            zone_nets.setdefault(net, set()).update(layers)
    layers = [l[1] for l in (child(tree, 'layers') or [])[1:] if isinstance(l, list) and len(l) > 1 and str(l[1]).endswith('.Cu')]
    return Board(name=name or path.stem, path=path, parts=parts, edge=edge, tracks=tracks, vias=vias,
                 zone_nets=zone_nets, copper_layers=layers)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
class Config:
    """pcbcheck.json: boards, overlays and reference tables. See references/config.md."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.dir = self.path.parent
        self.raw = json.loads(self.path.read_text())
        self.out = self.p(self.raw.get('out', 'pcbcheck-out'))
        self.boards = self.raw['boards']

    def p(self, rel):
        if rel in (None, ''):
            return None
        q = Path(rel).expanduser()
        return q if q.is_absolute() else (self.dir / q).resolve()

    def table(self, key):
        return self.p(self.raw.get(key))

    def planned_sets(self, name):
        return int(self.boards[name].get('planned_sets', self.raw.get('planned_sets', 5)))

    def board_paths(self, name):
        b = self.boards[name]
        return {k: self.p(v) for k, v in b.items() if isinstance(v, str)}

    def load(self, name, pcb_override=None) -> Board:
        b = self.boards[name]
        board = read_board(pcb_override or self.p(b['pcb']), name, self.raw.get('fields'))
        board.cfg = b
        ov = b.get('parts_csv')
        if ov:
            cols = {'ref': 'ref', 'mpn': 'mpn', 'lcsc': 'lcsc', 'assembled': None, 'fitted': None,
                    'subsystem': 'subsystem', 'notes': 'notes', 'value': None, 'hand_fit': None}
            cols.update(ov.get('columns', {}))
            for r in csv.DictReader(open(self.p(ov['path']), newline='', encoding='utf-8')):
                part = board.parts.get(r.get(cols['ref'], ''))
                if not part:
                    continue
                part.overlay = r
                for k in ('mpn', 'lcsc', 'subsystem', 'notes'):
                    if cols.get(k) and r.get(cols[k], '').strip():
                        setattr(part, k, r[cols[k]].strip())
                part.lcsc = part.lcsc.upper()
                if cols.get('assembled'):
                    part.assembled = r.get(cols['assembled'], '').strip() in ov.get('assembled_values', ['1', 'yes', 'true'])
                if cols.get('fitted'):
                    part.fitted = r.get(cols['fitted'], '').strip() in ov.get('fitted_values', ['1', 'yes', 'true'])
                if cols.get('hand_fit'):
                    values = ov.get('hand_fit_values', ['1', 'yes', 'true'])
                    part.hand_fit = (r.get(cols['hand_fit']) or '').strip() in values
                    if part.hand_fit:
                        part.assembled = False
        nets = b.get('nets_csv')
        if nets:
            board.nets_csv = {r['net']: r for r in csv.DictReader(open(self.p(nets), newline='', encoding='utf-8'))}
        return board


# ---------------------------------------------------------------------------
# Results: each check writes CSV rows and a JSON summary with input hashes, read by gate.py.
# ---------------------------------------------------------------------------
def write_result(cfg: Config, board: str, check: str, rows: list, summary: dict, inputs: dict):
    """inputs: {label: path}. The gate recomputes these hashes, so a result for other files is stale."""
    d = cfg.out / board
    d.mkdir(parents=True, exist_ok=True)
    if rows:
        keys = list(rows[0].keys())
        for r in rows:
            for k in r:
                if k not in keys:
                    keys.append(k)
        with open(d / f'{check}.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, keys, lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    elif (d / f'{check}.csv').exists():
        # Overwrite any stale CSV from an earlier run rather than leaving old rows next to a new JSON.
        (d / f'{check}.csv').write_text('', encoding='utf-8')
    allin = config_inputs(cfg, board)
    allin.update({k: v for k, v in inputs.items() if v})
    if board == '_system':
        for n in cfg.boards:
            allin.update(config_inputs(cfg, n))
        allin.update({k: v for k, v in inputs.items() if v})
    csv_path = d / f'{check}.csv'
    summary = dict(summary, check=check, board=board, csv_sha256=sha256(csv_path) if csv_path.exists() else None,
                   inputs={k: {'path': str(v), 'sha256': sha256(v)} for k, v in allin.items() if Path(v).exists()})
    (d / f'{check}.json').write_text(json.dumps(summary, indent=1))
    return d / f'{check}.csv'


def finite_number(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) else None


def voltage_range(row):
    """Return normal and fault bounds in volts. Each 'same' inherits its matching normal bound."""
    row = row or {}
    lo, hi = (finite_number(row.get(f'normal_{end}_v')) for end in ('min', 'max'))
    if lo is None or hi is None or lo > hi:
        return None
    fault = []
    for end, normal in (('min', lo), ('max', hi)):
        raw = (row.get(f'fault_{end}_v') or '').strip()
        fault.append(normal if raw.lower() == 'same' else finite_number(raw))
    if None not in fault and fault[0] > fault[1]:
        fault = [None, None]
    return lo, hi, *fault


def drc_companions(pcb):
    """Local KiCad project, rules, schematic sheets and libraries copied into the DRC workspace."""
    return sorted(p for p in pcb.parent.iterdir() if (
        p.is_file() and (p.suffix == '.kicad_sch'
                         or p.name in (f'{pcb.stem}.kicad_pro', f'{pcb.stem}.kicad_dru',
                                       'fp-lib-table', 'sym-lib-table'))
        or p.is_dir() and p.suffix in ('.pretty', '.kicad_sym')
        or p.is_file() and p.suffix == '.kicad_sym'
    ))


def mpn_key(s: str) -> str:
    """File name for a part's datasheet table: the MPN with characters outside [A-Za-z0-9._-] replaced by '_'."""
    return re.sub(r'[^A-Za-z0-9._-]', '_', s or '')


def norm(s: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', (s or '').upper())


def load_accepted(cfg, board, check):
    """Judged exceptions: accepted.csv rows board,check,item,evidence. A FAIL whose item is listed is reported
    as 'accepted' with the evidence beside it, so the gate passes and the judgement stays visible."""
    import csv as _csv
    p = cfg.table('accepted')
    if not p or not p.exists():
        return {}
    return {r['item']: r['evidence'] for r in _csv.DictReader(open(p, newline='', encoding='utf-8'))
            if r['board'] == board and r['check'] == check and (r.get('evidence') or '').strip()}
