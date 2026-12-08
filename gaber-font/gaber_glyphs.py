"""
Glyph recipes for Gaber — Gabriel Winkler's handwriting.

Every traced glyph points at pen strokes in the source PDF (iPad notes,
"AMEC 4..pdf"). A stroke is addressed by its index in PyMuPDF's
page.get_drawings() list. A stroke can be clipped to a box when a letter is
part of a joined cursive word:

    idx                       whole stroke
    (idx, x0, x1)             only the part with x0 <= x <= x1
    (idx, x0, x1, y0, y1)     only the part inside that box

Normalisation (source points -> font units):
    base / top given   scale = H[cls] / (base - top); `base` maps to y = 0
    otherwise          the glyph's own bbox is fitted to H[cls]

Extra options: dx, dy (font units), sx (horizontal stretch), mirror (x),
rot180, lsb / rsb overrides.
"""

# target heights in font units (UPM 1000)
H = {
    'x':   430,   # x-height
    'cap': 720,   # capitals
    'asc': 790,   # b d f h k l
    'dig': 700,   # figures
    'brk': 860,   # brackets / slash
    't':   640,
}

def G(page, strokes, cls='x', base=None, top=None, **kw):
    return dict(page=page, strokes=strokes, cls=cls, base=base, top=top, **kw)

TRACED = {
    # ---------------- capitals ----------------
    'A': G(2, [385, 386, 387], 'cap'),
    'B': G(2, [200, 201], 'cap'),
    'C': G(2, [163], 'cap'),
    'D': G(2, [214, (215, 't', 0, 72)], 'cap'),
    'E': G(2, [240, 241, 242, 243], 'cap'),
    'F': G(2, [449, 450, 451], 'cap'),
    'G': G(2, [238], 'cap'),
    'H': G(2, [246, 247, 248], 'cap'),
    'I': G(2, [244], 'cap'),
    'L': G(2, [239], 'cap'),
    'M': G(2, [447, 448], 'cap'),
    'O': G(2, [446], 'cap'),
    'P': G(2, [208, 209], 'cap'),
    'Q': G(2, [131, 132], 'cap'),
    'R': G(2, [444, 445], 'cap'),
    'S': G(2, [441], 'cap'),
    'T': G(2, [442, 443], 'cap'),
    'U': G(3, [185], 'cap'),
    'V': G(3, [191], 'cap'),
    'Z': G(2, [429], 'cap'),
    'uni1E9E': G(2, [458, 459], 'cap'),          # capital sharp s, from "FLIEẞT"

    # ---------------- lowercase ----------------
    'a': G(2, [(130, 't', 11, 28)], base=176, top=166),
    'b': G(2, [(134, 't', 81, 100)], base=177, top=166),
    'c': G(2, [163]),                       # his C at x-height (his own c is loopy)
    'd': G(2, [(130, 't', 28.5, 48)], base=176, top=166),
    'e': G(2, [187]),
    'f': G(2, [228], base=416, top=406),
    'g': G(2, [(130, 't', 76.5, 100)], base=176, top=166),
    'h': G(2, [(166, 't', 29, 89)], base=288, top=279),
    'i': G(2, [(172, 't', 0, 16), 171], base=286, top=277),
    'j': G(5, [(152, 't', 0, 29)], base=497, top=488),
    'k': G(2, [(174, 69, 84.5)], base=288, top=279),
    'l': G(2, [(134, 't', 35, 54)], base=177, top=166),
    'm': G(2, [378]),
    'n': G(2, [(378, 't', 0, 68)]),          # his m, one arch short
    'o': G(2, [(166, 't', 0, 24)], base=288, top=279),
    'p': G(2, [379, 380], base=656, top=643),
    'q': G(6, [163], base=210.5, top=203.5),
    'r': G(2, [382]),                       # the standalone r in "Ampere"
    's': G(2, [441]),                       # his S at x-height (his own s is Schreibschrift)
    't': G(2, [(172, 't', 64, 100), 173], base=286, top=277),
    'u': G(2, [(130, 't', 48, 64.5)], base=176, top=166),
    'v': G(3, [191]),                       # his V at x-height
    'x': G(6, [238, 239], sx=0.75),
    'y': G(6, [(118, 't', 22, 62)], base=69, top=55),
    'z': G(2, [197, 198]),
    'germandbls': G(2, [(218, 't', 55, 86)], base=414, top=405),
    'dotaccent': G(2, [171], base=286, top=277),

    # ---------------- figures ----------------
    'zero':  G(2, [149], 'dig'),
    'one':   G(2, [138], 'dig'),
    'two':   G(2, [143], 'dig'),
    'four':  G(2, [144, 145], 'dig'),
    'six':   G(2, [141], 'dig'),
    'eight': G(2, [151], 'dig'),
    'nine':  G(2, [141], 'dig', rot180=True),   # his 6, turned

    # ---------------- punctuation ----------------
    'period':   G(2, [199], base=366, top=358),
    'comma':    G(2, [384], base=656, top=643),
    'colon':    G(2, [203, 204], base=366, top=358),
    'exclam':   G(2, [249, 250], 'cap'),
    'hyphen':   G(2, [95], base=34, top=24, dy=-170),
    'slash':    G(2, [212], 'brk', dy=-70),
    'bracketleft':  G(2, [133], 'brk', dy=-70),
    'bracketright': G(2, [137], 'brk', dy=-70),
    'parenleft':    G(3, [204], 'brk', dy=-70),
    'parenright':   G(6, [244], 'brk', dy=-70),
    'equal':    G(2, [139, 140], base=222, top=206, cls='dig'),
    'periodcentered': G(2, [147], base=222, top=206, cls='dig'),
    'dieresiscomb':   G(2, [219, 220], base=414, top=405),
}
