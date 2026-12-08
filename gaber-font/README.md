# Gaber

Gabriel Winkler's handwriting as a font family, built from the pen strokes in
his iPad notes (`AMEC 4..pdf`). The notes store ink as vector centre lines with
a round pen, so the glyphs are his actual strokes, re-inked at a chosen pen width.

| File | Style | Pen |
|---|---|---|
| `fonts/Gaber-Regular.ttf` | Regular | 72 units |
| `fonts/Gaber-Italic.ttf` | Italic (12°) | 72 units |
| `fonts/Gaber-Bold.ttf` | Bold | 118 units |
| `fonts/Gaber-BoldItalic.ttf` | Bold Italic (12°) | 118 units |

The web versions (`.woff2`) are written to `public/fonts/`.

## Install in Font Book

Select all four `.ttf` files in `fonts/`, double-click, and press **Install**
(or drag them into Font Book). They group as one family, *Gaber*, with four
styles, so ⌘B / ⌘I work in any app.

## Coverage

A–Z, a–z, 0–9, ÄÖÜäöüßẞ, é è á à, and common punctuation and symbols
(`. , : ; ! ? " ' ( ) [ ] { } - – — / \ @ & % # * + = < > € $ ° × → ← … © •`).

**Traced from the notes:** every capital except J K N X Y, all lowercase, the
figures 0 1 2 4 6 8, and `. , : ! - / ( ) [ ] = ·`. A few lowercase letters
use his capital at x-height, because his own forms are Schreibschrift and hard
to read in type: c (his C), s (his S), v (his V), and w (two of his V's).
n is his m with one arch removed. X is his x at cap height, and 9 is his 6
turned upside down.

**Constructed in his ductus:** J K N Y, 3 5 7, `? ; ' " & @ # % * + _ < > ^ ~`,
braces, arrows, €, ©, °, ×, the dashes, and the accents (acute and grave).

## Rebuild

```bash
python3 -m venv .venv && .venv/bin/pip install pymupdf shapely fonttools brotli pillow
.venv/bin/python build_gaber.py "/path/to/AMEC 4..pdf"            # fonts
.venv/bin/python build_gaber.py "/path/to/AMEC 4..pdf" --preview   # centre-line contact sheet
```

Glyph recipes live in `gaber_glyphs.py`. Each glyph points at stroke indices
on a page of the PDF, optionally cut by position along the stroke
(`(idx, 't', from%, to%)`). Cutting by position is the reliable way to separate
letters that are joined in one cursive stroke.
