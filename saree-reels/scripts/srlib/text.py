"""Text rendering with HarfBuzz shaping, so Tamil vowel signs and ligatures are correct."""
from functools import lru_cache
import sys
from pathlib import Path
import numpy as np
from .common import FONTS

# key: (file, weight). Tamil-capable fonts are marked in TAMIL.
F = dict(playfair=("PlayfairDisplay", 700), playfair_i=("PlayfairItalic", 700), cormorant=("Cormorant", 700), bebas=("BebasNeue", 0),
         anton=("Anton", 0), cinzel=("Cinzel", 800), marcellus=("Marcellus", 0), yatra=("YatraOne", 0), rozha=("RozhaOne", 0),
         bodoni=("BodoniModa", 800), italiana=("Italiana", 0), dmsans=("DMSans", 700), dmsans_b=("DMSans", 800), poppins=("Poppins", 0),
         caveat=("Caveat", 700), dancing=("DancingScript", 700), abril=("AbrilFatface", 0), syne=("Syne", 800), gilda=("GildaDisplay", 0),
         kaushan=("KaushanScript", 0), catamaran=("Catamaran", 700), catamaran_l=("Catamaran", 700), tiro=("TiroTamil", 0), arima=("Arima", 600),
         kavivanar=("Kavivanar", 0), coiny=("Coiny", 0), baloo=("BalooThambi2", 800), anek=("AnekTamil", 800), anek_l=("AnekTamil", 700),
         notoserif=("NotoSerifTamil", 700), mukta=("MuktaMalar", 0))
TAMIL = {"catamaran", "catamaran_l", "tiro", "arima", "kavivanar", "coiny", "baloo", "anek", "anek_l", "notoserif", "mukta"}
THIN = {"italiana": .03, "marcellus": .022, "gilda": .022, "cormorant": .018, "tiro": .016, "kavivanar": .016, "caveat": .012, "dancing": .012, "playfair_i": .012}   # stroke added so they read on patterned fabric
SYSTEM = ["C:/Windows/Fonts/Nirmala.ttc", "C:/Windows/Fonts/Nirmala.ttf", "C:/Windows/Fonts/seguisym.ttf",
          "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"]


@lru_cache(None)
def face(key):
    import freetype, uharfbuzz as hb
    path, wt = (key, 0) if key not in F else (str(FONTS / (F[key][0] + ".ttf")), F[key][1])
    data = Path(path).read_bytes()
    ft = freetype.Face(path) if path.isascii() else freetype.Face(__import__("io").BytesIO(data))
    hf = hb.Font(hb.Face(data))
    if wt:
        axes = ft.get_variation_info().axes
        ft.set_var_design_coords([min(max(wt, a.minimum), a.maximum) if a.tag == "wght" else a.default for a in axes])
        hf.set_variations({"wght": wt})
    return ft, hf, hf.face.upem


@lru_cache(None)
def has(key, ch):
    ft = face(key)[0]
    if not ft.get_char_index(ch):
        return False
    if ch != "\u20b9":
        return True
    ft.set_pixel_sizes(0, 40)  # some fonts map the rupee sign to an empty glyph
    ft.load_char(ch)
    return ft.glyph.bitmap.width > 0


@lru_cache(None)
def system_fonts():
    return tuple(p for p in SYSTEM if Path(p).exists())


def runs(text, chain):
    """Split into runs by the first font in the chain that has the glyph."""
    out = []
    for ch in text:
        k = next((k for k in (*chain, "mukta", "dmsans", *system_fonts()) if has(k, ch)), None)
        if k is None and ch not in "\u200c\u200d":
            continue  # nothing can draw it: drop rather than show a box
        if out and (ch in " \u200c\u200d" or out[-1][0] == k):
            out[-1][1] += ch
        elif k:
            out.append([k, ch])
    return out


@lru_cache(4096)
def line(text, chain, size, track=0.0):
    """-> list of (mask, x, y, cluster_id), width, ascent, descent. track in em, Latin only."""
    import uharfbuzz as hb, freetype
    x, glyphs, cid, asc, desc = 0.0, [], 0, size * .72, size * .1
    for key, s in runs(text, chain):
        ft, hf, upem = face(key)
        ft.set_pixel_sizes(0, int(size))
        sc = size / upem
        buf = hb.Buffer()
        buf.add_str(s)
        buf.guess_segment_properties()
        hb.shape(hf, buf, {"lnum": True, "kern": True})
        last = None
        for inf, pos in zip(buf.glyph_infos, buf.glyph_positions):
            if inf.cluster != last:
                last, cid = inf.cluster, cid + 1
            ft.load_glyph(inf.codepoint, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
            b = ft.glyph.bitmap
            if b.width and b.rows:
                m = np.array(b.buffer, np.uint8).reshape(b.rows, b.pitch)[:, :b.width]
                gx, gy = x + pos.x_offset * sc + ft.glyph.bitmap_left, -pos.y_offset * sc - ft.glyph.bitmap_top
                glyphs.append((m, gx, gy, cid))
                asc, desc = max(asc, -gy), max(desc, gy + b.rows)
            x += pos.x_advance * sc + (0 if key in TAMIL and any("\u0b80" <= c <= "\u0bff" for c in s) else track * size)
    return glyphs, max(1, x - track * size), asc, desc


def fit(text, chain, size, maxw, max_lines=2, track=0.0, min_size=34):
    """Wrap to max_lines and shrink until it fits. -> (lines, size)"""
    words = text.split()
    while True:
        lines, cur = [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if cur and line(t, chain, size, track)[1] > maxw:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        ok = len(lines) <= max_lines and all(line(l, chain, size, track)[1] <= maxw for l in lines)
        if ok or size <= min_size:
            if len(lines) == 2 and len(words) > 2:  # balance so one word is not left alone
                best = min(range(1, len(words)), key=lambda i: max(line(" ".join(words[:i]), chain, size, track)[1], line(" ".join(words[i:]), chain, size, track)[1]))
                lines = [" ".join(words[:best]), " ".join(words[best:])]
            return lines, size
        size = int(size * .94)


def block(lines, chain, size, align="center", track=0.0, lead=1.12):
    """Rasterise lines once. -> alpha mask, cluster map (order index per pixel), n clusters, pad"""
    L = [line(l, chain, size, track) for l in lines]
    pad = int(size * .25) + 8
    w = int(max(l[1] for l in L)) + 2 * pad
    ys, y = [], pad
    for i, (g, lw, a, d) in enumerate(L):
        y += a
        ys.append(y)
        y += d + (size * (lead - 1) if i < len(L) - 1 else 0)
    h = int(y) + pad
    A, C, base = np.zeros((h, w), np.uint8), np.zeros((h, w), np.int16), 0
    for (g, lw, a, d), yy in zip(L, ys):
        x0 = pad if align == "left" else (w - pad - lw) if align == "right" else (w - lw) / 2
        top = 0
        for m, gx, gy, c in g:
            X, Y = int(round(x0 + gx)), int(round(yy + gy))
            X2, Y2 = min(w, X + m.shape[1]), min(h, Y + m.shape[0])
            sx, sy = max(0, -X), max(0, -Y)
            X, Y = max(0, X), max(0, Y)
            if X2 <= X or Y2 <= Y:
                continue
            mm = m[sy: sy + Y2 - Y, sx: sx + X2 - X]
            r = A[Y:Y2, X:X2]
            C[Y:Y2, X:X2][mm > r] = base + c
            np.maximum(r, mm, out=r)
            top = max(top, c)
        base += top
    return A, C, max(1, base), pad
