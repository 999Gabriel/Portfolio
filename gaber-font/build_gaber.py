#!/usr/bin/env python3
"""
Build the Gaber font family from Gabriel Winkler's handwritten notes.

The source PDF stores iPad ink as vector pen strokes (centre lines + a round
pen). We pick strokes per glyph (see gaber_glyphs.py), normalise them to a
shared set of metrics, then "write" them again with a round pen of a chosen
width. That's what makes a real family possible:

    Regular      pen 72 u, upright
    Bold         pen 118 u, upright
    Italic       pen 72 u, centre lines sheared 12° before the pen runs
    Bold Italic  pen 118 u, sheared 12°

usage:
    python build_gaber.py SOURCE.pdf            # build fonts
    python build_gaber.py SOURCE.pdf --preview  # contact sheet of centre lines

requires: pymupdf shapely fonttools brotli pillow
"""
import math
import sys
from pathlib import Path

import fitz
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, MultiPolygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from gaber_glyphs import TRACED, H

HERE = Path(__file__).resolve().parent
OUT = HERE / 'fonts'
WEB = HERE.parent / 'public' / 'fonts'

UPM = 1000
SLANT_DEG = 12
STYLES = [
    # name,          weight, pen, italic
    ('Regular',      400,  72, False),
    ('Italic',       400,  72, True),
    ('Bold',         700, 118, False),
    ('Bold Italic',  700, 118, True),
]
SIDE = 12          # side bearing added to each side of the inked bbox (his entry/exit
                   # strokes already carry space, so this stays tight)
SPACE = 270
SIMPLIFY = 1.1     # outline simplification tolerance, font units


# ---------------------------------------------------------------- geometry
def bez(p0, p1, p2, p3, n=None):
    if n is None:
        d = math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)
        n = max(4, int(d / 6))
    out = []
    for k in range(n + 1):
        t = k / n; m = 1 - t
        out.append((m**3*p0[0] + 3*m*m*t*p1[0] + 3*m*t*t*p2[0] + t**3*p3[0],
                    m**3*p0[1] + 3*m*m*t*p1[1] + 3*m*t*t*p2[1] + t**3*p3[1]))
    return out


def flatten_drawing(d):
    pts = []
    for it in d['items']:
        if it[0] == 'l':
            a, b = it[1], it[2]
            if not pts: pts.append((a.x, a.y))
            pts.append((b.x, b.y))
        elif it[0] == 'c':
            p0, p1, p2, p3 = [(p.x, p.y) for p in it[1:5]]
            seg = bez(p0, p1, p2, p3, n=max(4, int((math.dist(p0, p1)+math.dist(p1, p2)+math.dist(p2, p3)) / 0.25)))
            if pts: seg = seg[1:]
            pts.extend(seg)
    return pts


class Source:
    def __init__(self, pdf):
        self.doc = fitz.open(pdf)
        self.cache = {}

    def stroke(self, page, idx):
        if page not in self.cache:
            self.cache[page] = self.doc[page - 1].get_drawings()
        d = self.cache[page][idx]
        assert d['type'] == 's', f'p{page}#{idx} is not a pen stroke'
        return flatten_drawing(d)


def lines_of(geom):
    if geom.is_empty: return []
    if geom.geom_type == 'LineString': return [list(geom.coords)]
    if geom.geom_type == 'Point': return [[geom.coords[0]]]
    out = []
    for g in getattr(geom, 'geoms', []): out += lines_of(g)
    return out


def take(src, page, spec):
    """Polylines (source coords) for one stroke spec."""
    if isinstance(spec, int):
        pts = src.stroke(page, spec)
        return [pts]
    idx, *b = spec
    pts = src.stroke(page, idx)
    if b[0] == 't':
        # slice by position along the stroke, in percent of its length —
        # the reliable way to cut one letter out of a joined cursive word
        t0, t1 = b[1] / 100, b[2] / 100
        cum = [0.0]
        for a, c in zip(pts, pts[1:]): cum.append(cum[-1] + math.dist(a, c))
        lo, hi = t0 * cum[-1], t1 * cum[-1]
        return [[p for p, d in zip(pts, cum) if lo <= d <= hi]]
    x0, x1 = b[0], b[1]
    y0, y1 = (b[2], b[3]) if len(b) == 4 else (-1e9, 1e9)
    clipped = lines_of(LineString(pts).intersection(box(x0, y0, x1, y1)))
    return [c for c in clipped if len(c) > 1 and LineString(c).length > 0.6]


def bounds(polys):
    xs = [p[0] for pl in polys for p in pl]; ys = [p[1] for pl in polys for p in pl]
    return min(xs), min(ys), max(xs), max(ys)


def traced(src, r):
    polys = []
    for s in r['strokes']:
        polys += take(src, r['page'], s)
    x0, y0, x1, y1 = bounds(polys)
    base = r['base'] if r['base'] is not None else y1
    top = r['top'] if r['top'] is not None else y0
    s = H[r['cls']] / (base - top)
    sx = r.get('sx', 1.0)
    out = [[((x - x0) * s * sx, (base - y) * s) for x, y in pl] for pl in polys]
    if r.get('rot180') or r.get('mirror'):
        bx0, by0, bx1, by1 = bounds(out)
        if r.get('rot180'):
            out = [[(bx1 - x, by1 + by0 - y) for x, y in pl] for pl in out]
        else:
            out = [[(bx1 - x, y) for x, y in pl] for pl in out]
    dx, dy = r.get('dx', 0), r.get('dy', 0)
    return [[(x + dx, y + dy) for x, y in pl] for pl in out]


def shift(polys, dx=0, dy=0):
    return [[(x + dx, y + dy) for x, y in pl] for pl in polys]


def scale(polys, sx, sy=None, ox=0, oy=0):
    sy = sx if sy is None else sy
    return [[(ox + (x - ox) * sx, oy + (y - oy) * sy) for x, y in pl] for pl in polys]


def slant(polys, k=0.16):
    """his hand leans right; constructed glyphs lean with it"""
    return [[(x + k * y, y) for x, y in pl] for pl in polys]


# ------------------------------------------------- constructed glyphs
def L(*pts):            # straight polyline
    return [list(pts)]


def B(*pts):            # chained cubic béziers: p0 c1 c2 p1 c1 c2 p2 ...
    out = [pts[0]]
    for i in range(1, len(pts) - 1, 3):
        out += bez(out[-1], pts[i], pts[i+1], pts[i+2])[1:]
    return [out]


def ring(cx, cy, rx, ry, a0=0, a1=360, n=48):
    return [[(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
              cy + ry * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]]


def dot(x, y):
    return [[(x, y), (x + 0.5, y + 0.5)]]


def constructed(g):
    """Glyphs his notes never contain, drawn as centre lines in his ductus."""
    C = {}
    C['J'] = slant(B((150, 720), (330, 730), (420, 700), (420, 700))
                   + B((360, 715), (350, 400), (380, 90), (230, 10), (120, -40), (40, 60), (70, 170)))
    C['K'] = slant(B((110, 720), (100, 480), (95, 240), (85, 0))
                   + B((420, 720), (300, 560), (180, 420), (110, 330))
                   + B((140, 370), (240, 250), (330, 110), (440, 0)))
    C['N'] = slant(B((90, 0), (95, 240), (100, 480), (105, 720))
                   + B((105, 720), (200, 480), (330, 230), (420, 0))
                   + B((420, 0), (425, 240), (430, 480), (440, 730)))
    C['Y'] = slant(B((40, 720), (60, 560), (160, 400), (250, 330))
                   + B((470, 730), (380, 480), (260, 300), (250, 180), (245, 100), (240, 40), (235, 0)))
    C['three'] = slant(B((70, 620), (160, 730), (380, 720), (370, 560), (360, 430), (230, 400), (200, 400))
                       + B((200, 400), (420, 380), (430, 160), (330, 60), (230, -30), (90, 10), (50, 110)))
    C['five'] = slant(L((410, 700), (130, 690), (110, 420))
                      + B((110, 420), (300, 500), (450, 400), (430, 220), (410, 40), (220, -30), (50, 80)))
    C['seven'] = slant(L((60, 690), (420, 700)) + B((420, 700), (330, 520), (240, 260), (190, 0))
                       + L((180, 360), (380, 360)))
    C['question'] = slant(B((70, 560), (100, 760), (420, 760), (390, 560), (370, 430), (230, 420), (230, 240))
                          + dot(230, 40))
    C['quotesingle'] = slant(L((110, 730), (95, 520)))
    C['quotedbl'] = slant(L((90, 730), (75, 520)) + L((250, 730), (235, 520)))
    C['ampersand'] = slant(B((470, 20), (300, 180), (130, 400), (130, 560), (130, 760), (380, 760), (330, 580),
                             (290, 440), (40, 380), (40, 170), (40, -30), (330, -20), (480, 300)))
    C['at'] = (B((560, 340), (560, 120), (460, 0), (320, 0), (150, 0), (40, 170), (40, 370),
                 (40, 620), (220, 740), (390, 740), (620, 740), (760, 560), (760, 380),
                 (760, 170), (650, 120), (590, 160), (550, 190), (560, 300), (560, 340))
               + ring(420, 360, 140, 150, 0, 360))
    C['numbersign'] = slant(L((180, 640), (150, 40)) + L((390, 640), (360, 40))
                            + L((60, 450), (500, 460)) + L((40, 230), (480, 240)))
    C['percent'] = (slant(L((560, 720), (60, 0))) + ring(160, 560, 90, 130) + ring(470, 150, 90, 130))
    C['asterisk'] = slant(L((210, 720), (210, 400)) + L((70, 650), (350, 470)) + L((350, 650), (70, 470)))
    C['plus'] = slant(L((40, 300), (420, 310)) + L((230, 120), (230, 500)))
    C['underscore'] = L((0, -110), (520, -110))
    C['less'] = L((420, 560), (60, 310), (420, 60))
    C['greater'] = L((60, 560), (420, 310), (60, 60))
    C['asciicircum'] = L((60, 520), (230, 720), (400, 520))
    C['asciitilde'] = B((40, 300), (120, 420), (200, 400), (250, 330), (300, 260), (380, 240), (460, 360))
    C['grave'] = L((80, 760), (200, 620))
    C['acutecomb'] = L((200, 760), (80, 620))
    C['gravecomb'] = L((80, 760), (200, 620))
    C['braceleft'] = slant(B((330, 760), (180, 760), (220, 450), (190, 380), (170, 330), (100, 310), (60, 310))
                           + B((60, 310), (100, 310), (170, 290), (190, 240), (220, 170), (180, -140), (330, -140)))
    C['braceright'] = slant(B((40, 760), (190, 760), (150, 450), (180, 380), (200, 330), (270, 310), (310, 310))
                            + B((310, 310), (270, 310), (200, 290), (180, 240), (150, 170), (190, -140), (40, -140)))
    C['bar'] = slant(L((120, 780), (120, -150)), 0.08)
    C['backslash'] = L((40, 780), (420, -100))
    C['degree'] = ring(170, 610, 100, 110)
    C['multiply'] = slant(L((70, 480), (380, 100)) + L((380, 480), (70, 100)))
    C['arrowright'] = B((40, 320), (300, 300), (520, 330), (760, 320)) + L((600, 470), (770, 320), (590, 170))
    C['arrowleft'] = B((780, 320), (520, 300), (300, 330), (60, 320)) + L((220, 470), (50, 320), (230, 170))
    C['arrownortheast'] = B((90, 70), (240, 230), (400, 400), (560, 590)) + L((300, 610), (575, 605), (565, 340))
    C['endash'] = B((40, 250), (200, 270), (360, 240), (500, 260))
    C['emdash'] = B((40, 250), (330, 270), (640, 240), (920, 260))
    C['bullet'] = ring(170, 320, 30, 30)
    C['euro'] = (slant(B((520, 620), (450, 720), (330, 730), (240, 690), (60, 600), (50, 100), (250, 20),
                         (360, -20), (470, 30), (530, 110)))
                 + slant(L((0, 430), (380, 440)) + L((0, 280), (360, 290))))
    C['copyright'] = (ring(380, 360, 360, 370)
                      + slant(B((490, 520), (440, 590), (330, 600), (270, 560), (150, 480), (160, 240), (280, 170),
                                (360, 120), (450, 150), (500, 210)), 0.05))
    return C[g]


def build_glyphs(src):
    """name -> centre-line polylines in font units (upright)."""
    gl = {}
    for name, r in TRACED.items():
        try:
            gl[name] = traced(src, r)
        except (ValueError, AssertionError, IndexError) as e:
            raise SystemExit(f'glyph {name!r}: {e}')

    # capitals that only exist as lowercase in the notes: his x, at cap height
    gl['X'] = traced(src, dict(page=6, strokes=[238, 239], cls='cap', base=None, top=None, sx=0.62))

    # crossbars he set very low (fast note-taking) are lifted to where a reader expects them
    tb = scale(gl['t'], 1.0, 0.8)                 # his t runs as tall as an l; shorten it
    bar = tb[-1]; bar_y = sum(y for _, y in bar) / len(bar)
    gl['t'] = tb[:-1] + shift([bar], 0, 410 - bar_y)
    hb = gl['H']; gl['H'] = hb[:2] + shift(hb[2:], 0, 190)
    # his f is a loop with no bar; add one at x-height through the stem
    f = gl['f']; near = [pt for pl in f for pt in pl if 380 < pt[1] < 480]
    fx = sum(pt[0] for pt in near) / len(near)
    gl['f'] = f + B((fx - 120, 420), (fx - 40, 432), (fx + 40, 438), (fx + 120, 440))

    # W / w: two of his V's, overlapping like a written W
    for big, small, cls in (('W', 'V', 'cap'), ('w', 'v', 'x')):
        v = gl[small]; vx0, _, vx1, _ = bounds(v)
        v = scale(v, 0.78, 1.0)
        gl[big] = v + shift(v, (vx1 - vx0) * 0.78 * 0.62)

    # j: his j stroke + the dot from his i, kept at the i-dot height
    j = gl['j']; dt = gl.pop('dotaccent')
    topx = max((pt for pl in j for pt in pl), key=lambda pt: pt[1])[0]
    dx0, _, dx1, _ = bounds(dt)
    gl['j'] = j + shift(dt, topx + 30 - (dx0 + dx1) / 2, 0)

    for name in ['J', 'K', 'N', 'Y', 'three', 'five', 'seven', 'question', 'quotesingle', 'quotedbl', 'ampersand', 'at',
                 'numbersign', 'percent', 'asterisk', 'plus', 'underscore', 'less', 'greater', 'asciicircum',
                 'asciitilde', 'grave', 'braceleft', 'braceright', 'bar', 'backslash', 'degree', 'multiply',
                 'arrowright', 'arrowleft', 'arrownortheast', 'endash', 'emdash', 'bullet', 'euro', 'copyright',
                 'acutecomb', 'gravecomb']:
        gl[name] = constructed(name)

    # dollar: his S with a stroke through it
    S = gl['S']; sx0, sy0, sx1, sy1 = bounds(S); mid = (sx0 + sx1) / 2
    gl['dollar'] = S + slant(L((mid - 40, sy1 + 90), (mid - 40, sy0 - 90)), 0.1)

    # quotes made from his comma
    cm = gl['comma']; cx0, cy0, cx1, cy1 = bounds(cm)
    cm0 = shift(cm, -cx0, -cy0)                                    # comma, bbox at origin
    hgt = cy1 - cy0
    rot = [[(cx1 - cx0 - x, hgt - y) for x, y in pl] for pl in cm0]  # turned comma
    gl['quoteright'] = shift(cm0, 0, 720 - hgt)
    gl['quoteleft'] = shift(rot, 0, 720 - hgt)
    gl['quotesinglbase'] = shift(cm0, 0, cy0)
    gl['quotedblright'] = gl['quoteright'] + shift(gl['quoteright'], 150)
    gl['quotedblleft'] = gl['quoteleft'] + shift(gl['quoteleft'], 150)
    gl['quotedblbase'] = gl['quotesinglbase'] + shift(gl['quotesinglbase'], 150)
    gl['semicolon'] = gl['comma'] + shift(gl['period'], (bounds(gl['comma'])[2] - bounds(gl['period'])[2]) + 10, 300)
    gl['ellipsis'] = gl['period'] + shift(gl['period'], 170) + shift(gl['period'], 340)

    # accented letters: base + mark centred on the base's inked x-range
    def accented(base_name, mark_name, y):
        b = gl[base_name]; m = gl[mark_name]
        bx0, by0, bx1, by1 = bounds(b); mx0, my0, mx1, my1 = bounds(m)
        cx = (bx0 + bx1) / 2 if base_name not in 'ao' else (bx0 + bx1) / 2 - 15
        return b + shift(m, cx - (mx0 + mx1) / 2, y - my0)

    for base_name, mark_name, y, out in [
        ('a', 'dieresiscomb', 560, 'adieresis'), ('o', 'dieresiscomb', 560, 'odieresis'),
        ('u', 'dieresiscomb', 560, 'udieresis'),
        ('A', 'dieresiscomb', 820, 'Adieresis'), ('O', 'dieresiscomb', 820, 'Odieresis'),
        ('U', 'dieresiscomb', 820, 'Udieresis'),
        ('e', 'acutecomb', 530, 'eacute'), ('e', 'gravecomb', 530, 'egrave'),
        ('a', 'acutecomb', 530, 'aacute'), ('a', 'gravecomb', 530, 'agrave'),
    ]:
        gl[out] = accented(base_name, mark_name, y)
    return gl


CMAP = {
    **{c: c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'},
    '0': 'zero', '1': 'one', '2': 'two', '3': 'three', '4': 'four', '5': 'five', '6': 'six', '7': 'seven',
    '8': 'eight', '9': 'nine', ' ': 'space', ' ': 'space',
    '.': 'period', ',': 'comma', ':': 'colon', ';': 'semicolon', '!': 'exclam', '?': 'question',
    '-': 'hyphen', '‐': 'hyphen', '–': 'endash', '—': 'emdash', '/': 'slash', '\\': 'backslash',
    '(': 'parenleft', ')': 'parenright', '[': 'bracketleft', ']': 'bracketright', '{': 'braceleft',
    '}': 'braceright', '=': 'equal', '+': 'plus', '<': 'less', '>': 'greater', '*': 'asterisk',
    '&': 'ampersand', '@': 'at', '#': 'numbersign', '%': 'percent', '$': 'dollar', '_': 'underscore',
    '^': 'asciicircum', '~': 'asciitilde', '`': 'grave', '|': 'bar', "'": 'quotesingle', '"': 'quotedbl',
    '‘': 'quoteleft', '’': 'quoteright', '‚': 'quotesinglbase', '“': 'quotedblleft',
    '”': 'quotedblright', '„': 'quotedblbase', '…': 'ellipsis', '·': 'periodcentered',
    '•': 'bullet', '°': 'degree', '×': 'multiply', '→': 'arrowright', '←': 'arrowleft', '↗': 'arrownortheast',
    '€': 'euro', '©': 'copyright',
    'ä': 'adieresis', 'ö': 'odieresis', 'ü': 'udieresis', 'Ä': 'Adieresis', 'Ö': 'Odieresis',
    'Ü': 'Udieresis', 'ß': 'germandbls', 'ẞ': 'uni1E9E', 'é': 'eacute', 'è': 'egrave',
    'á': 'aacute', 'à': 'agrave',
    '̈': 'dieresiscomb', '́': 'acutecomb', '̀': 'gravecomb',
}


# -------------------------------------------------------------- outlines
SLANT_ORIGIN = 215   # shear about mid x-height, so italics keep the upright spacing


def ink(polys, pen, italic):
    k = math.tan(math.radians(SLANT_DEG)) if italic else 0
    r = pen / 2
    parts = []
    for pl in polys:
        pl = [(x + k * (y - SLANT_ORIGIN), y) for x, y in pl]
        if len(pl) < 2 or LineString(pl).length < 1:
            parts.append(Point(pl[0]).buffer(r * 1.08, quad_segs=10))
        else:
            parts.append(LineString(pl).buffer(r, quad_segs=10, cap_style='round', join_style='round'))
    shape = unary_union(parts).simplify(SIMPLIFY, preserve_topology=True)
    polysh = list(shape.geoms) if isinstance(shape, MultiPolygon) else [shape]
    return [p for p in polysh if not p.is_empty and p.area > 4]


def contours(polygons):
    """TrueType: outer contours clockwise, holes counter-clockwise (y up)."""
    out = []
    for p in polygons:
        p = orient(p, sign=-1.0)
        for ring_ in [p.exterior, *p.interiors]:
            pts = [(round(x), round(y)) for x, y in list(ring_.coords)[:-1]]
            clean = [pt for i, pt in enumerate(pts) if pt != pts[i - 1]]
            if len(clean) >= 3: out.append(clean)
    return out


# --------------------------------------------------------------- the font
def build_font(gl, style, weight, pen, italic):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    order = ['.notdef', 'space'] + sorted(n for n in gl if gl[n])
    glyf, hmtx = {}, {}
    ymin_all, ymax_all = 0, 0

    p = TTGlyphPen(None)
    for c in ([(60, 0), (60, 700), (440, 700), (440, 0)], [(110, 50), (390, 50), (390, 650), (110, 650)]):
        p.moveTo(c[0]); [p.lineTo(q) for q in c[1:]]; p.closePath()
    glyf['.notdef'] = p.glyph(); hmtx['.notdef'] = (500, 60)
    glyf['space'] = TTGlyphPen(None).glyph(); hmtx['space'] = (SPACE, 0)

    zero_width = {'dieresiscomb', 'acutecomb', 'gravecomb'}
    for name in order[2:]:
        polys = ink(gl[name], pen, italic)
        cs = contours(polys)
        xs = [x for c in cs for x, _ in c]; ys = [y for c in cs for _, y in c]
        if italic:   # spacing comes from the upright drawing of the same glyph
            up = contours(ink(gl[name], pen, False))
            x0, x1 = min(x for c in up for x, _ in c), max(x for c in up for x, _ in c)
        else:
            x0, x1 = min(xs), max(xs)
        ymin_all = min(ymin_all, min(ys)); ymax_all = max(ymax_all, max(ys))
        if name in zero_width:   # combining marks hang over the previous glyph
            dx = -x1 - 20
            adv = 0
        else:
            side = SIDE + (6 if weight == 700 else 0)
            dx = side - x0
            adv = round(x1 - x0 + 2 * side)
        p = TTGlyphPen(None)
        for c in cs:
            p.moveTo((c[0][0] + dx, c[0][1])); [p.lineTo((x + dx, y)) for x, y in c[1:]]; p.closePath()
        glyf[name] = p.glyph()
        hmtx[name] = (adv, min(xs) + dx)

    cmap = {ord(ch): g for ch, g in CMAP.items() if g in glyf}

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyf)
    fb.setupHorizontalMetrics(hmtx)

    asc, desc = 900, -320
    fb.setupHorizontalHeader(ascent=asc, descent=desc, lineGap=60,
                             caretSlopeRise=1000 if italic else 1,
                             caretSlopeRun=round(1000 * math.tan(math.radians(SLANT_DEG))) if italic else 0)
    ps_style = style.replace(' ', '')
    fb.setupNameTable({
        'copyright': '© 2026 Gabriel Winkler',
        'familyName': 'Gaber',
        'styleName': style,
        'uniqueFontIdentifier': f'1.000;GWNK;Gaber-{ps_style}',
        'fullName': 'Gaber' if style == 'Regular' else f'Gaber {style}',
        'version': 'Version 1.000',
        'psName': f'Gaber-{ps_style}',
        'manufacturer': 'Gabriel Winkler',
        'designer': 'Gabriel Winkler',
        'description': "Gabriel Winkler's handwriting, traced from his own pen strokes.",
        'vendorURL': 'https://www.999gabriel.me',
        'designerURL': 'https://www.999gabriel.me',
    })
    fs = {('Regular'): 0x40, ('Italic'): 0x01, ('Bold'): 0x20, ('Bold Italic'): 0x21}[style] | 0x80
    fb.setupOS2(
        version=4, achVendID='GWNK', usWeightClass=weight, usWidthClass=5, fsType=0, fsSelection=fs,
        sTypoAscender=asc, sTypoDescender=desc, sTypoLineGap=60,
        usWinAscent=max(asc, ymax_all + 10), usWinDescent=max(-desc, -ymin_all + 10),
        sxHeight=H['x'], sCapHeight=H['cap'], ulCodePageRange1=1,
    )
    fb.setupPost(italicAngle=-SLANT_DEG if italic else 0, underlinePosition=-150, underlineThickness=round(pen * 0.6))
    font = fb.font
    font['head'].macStyle = (1 if weight == 700 else 0) | (2 if italic else 0)
    font['OS/2'].recalcUnicodeRanges(font)
    font['OS/2'].panose.bWeight = 8 if weight == 700 else 5
    font['OS/2'].panose.bFamilyType = 3          # script
    font['OS/2'].panose.bLetterForm = 9 if italic else 2
    return font


def preview(gl, path):
    from PIL import Image, ImageDraw, ImageFont
    names = [n for n in sorted(gl) if gl[n]]
    cols, cw, ch = 12, 150, 190
    rows = (len(names) + cols - 1) // cols
    img = Image.new('RGB', (cols * cw, rows * ch), 'white'); dr = ImageDraw.Draw(img)
    f = ImageFont.truetype('/System/Library/Fonts/Menlo.ttc', 11)
    s = 0.13
    for i, n in enumerate(names):
        ox, oy = (i % cols) * cw, (i // cols) * ch
        by = oy + 140
        for y, colr in ((0, (200, 200, 255)), (H['x'], (230, 230, 255)), (H['cap'], (230, 230, 255))):
            dr.line([(ox, by - y * s), (ox + cw, by - y * s)], fill=colr)
        for pl in gl[n]:
            pts = [(ox + 12 + x * s, by - y * s) for x, y in pl]
            if len(pts) > 1: dr.line(pts, fill='black', width=4, joint='curve')
            else: dr.ellipse([pts[0][0]-2, pts[0][1]-2, pts[0][0]+2, pts[0][1]+2], fill='black')
        dr.text((ox + 4, oy + 4), n, fill='red', font=f)
    img.save(path)
    print('preview ->', path)


def main():
    pdf = sys.argv[1]
    src = Source(pdf)
    gl = build_glyphs(src)
    if '--preview' in sys.argv:
        preview(gl, sys.argv[sys.argv.index('--preview') + 1] if len(sys.argv) > sys.argv.index('--preview') + 1
                else str(HERE / 'preview.png'))
        return
    OUT.mkdir(exist_ok=True); WEB.mkdir(parents=True, exist_ok=True)
    for style, weight, pen, italic in STYLES:
        font = build_font(gl, style, weight, pen, italic)
        stem = f"Gaber-{style.replace(' ', '')}"
        font.save(OUT / f'{stem}.ttf')
        font.flavor = 'woff2'
        font.save(WEB / f'{stem}.woff2')
        print('built', stem)


if __name__ == '__main__':
    main()
