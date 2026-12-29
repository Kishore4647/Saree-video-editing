"""Frame compositor. A plan (JSON) goes in, 1080x1920 frames come out.

Coordinates in a plan are 0-1 for media (focus, region) and pixels on the 1080x1920 canvas for text.
Every shot fills the whole screen and nothing is laid over the picture except words: no frames, filters, tints or light.
"""
import math
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from . import text as T
from .common import H, W, FPS, imread

cv2.setNumThreads(1)
clamp = lambda x, a=0., b=1.: a if x < a else b if x > b else x
lerp = lambda a, b, u: a + (b - a) * u
io = lambda u: u * u * (3 - 2 * u)                    # ease in-out
out3 = lambda u: 1 - (1 - clamp(u)) ** 3              # ease out
out5 = lambda u: 1 - (1 - clamp(u)) ** 5
back = lambda u, s=1.7: 1 + (s + 1) * (clamp(u) - 1) ** 3 + s * (clamp(u) - 1) ** 2


def bgr(h):
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[:2], 16)], np.float32)


# ---------------------------------------------------------------- compositing
def over(dst, src, alpha, x=0, y=0):
    """Blend src (h,w,3 or colour) through alpha (0-1 float or uint8) at x,y with clipping."""
    h, w = alpha.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return dst
    s = np.s_[y0 - y: y1 - y, x0 - x: x1 - x]
    a = alpha[s]
    a = cv2.multiply(a, 1 / 255., dtype=cv2.CV_32F) if a.dtype == np.uint8 else np.ascontiguousarray(a, np.float32)
    r = dst[y0:y1, x0:x1]
    if getattr(src, "ndim", 1) == 3:
        c = src[s]
        c = c if c.dtype == np.uint8 else np.clip(c, 0, 255).astype(np.uint8)
    else:
        c = np.empty(r.shape, np.uint8); c[:] = np.asarray(src, np.float32).astype(np.uint8)
    r[:] = cv2.blendLinear(np.ascontiguousarray(r), np.ascontiguousarray(c), 1 - a, a).reshape(r.shape)
    return dst


def mix(a, b, p):
    p = clamp(p)
    return a if p <= 0 else b if p >= 1 else cv2.addWeighted(a, 1 - p, b, p, 0)


def mixmask(a, b, m):
    """b where m=1"""
    m = np.ascontiguousarray(m, np.float32)
    return cv2.blendLinear(np.ascontiguousarray(a), np.ascontiguousarray(b), 1 - m, m)


def affine(img, scale=1., dx=0., dy=0., rot=0., border=cv2.BORDER_REFLECT):
    M = cv2.getRotationMatrix2D((W / 2, H / 2), rot, scale)
    M[:, 2] += dx, dy
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=border)


# ---------------------------------------------------------------- media access
class Media:
    def __init__(s, m, cache):
        s.m, s.w, s.h, s.kind = m, m["w"], m["h"], m["kind"]
        s.cache = Path(cache)

    @lru_cache(4)
    def pyr(s):
        a = imread(s.m["path"])
        L = [a]
        while min(L[-1].shape[:2]) > 500:
            L.append(cv2.resize(L[-1], None, fx=.7071, fy=.7071, interpolation=cv2.INTER_AREA))
        return L

    @lru_cache(3)
    def vframe(s, key, i):
        d = s.cache / key
        n = len(list(d.glob("*.jpg"))) if key not in s.__dict__ else s.__dict__[key]
        s.__dict__[key] = n
        return imread(d / f"{clamp(i, 1, n):05d}.jpg")

    def crop(s, cx, cy, cw, ow, oh, vid=None):
        """Crop of width cw (px, source units) centred at cx,cy -> ow x oh, sub-pixel smooth."""
        if s.kind == "photo":
            L = s.pyr()
            q = cw / ow
            k = min(len(L) - 1, max(0, int(round(math.log(max(q, 1e-3)) / math.log(1.4142) - .3)))) if q > 1 else 0
            im = L[k]
        else:
            im = vid
        f = im.shape[1] / s.w
        z = ow / (cw * f)
        M = np.float32([[z, 0, ow / 2 - cx * f * z], [0, z, oh / 2 - cy * f * z]])
        return cv2.warpAffine(im, M, (ow, oh), flags=cv2.INTER_CUBIC if z > 1.15 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def lead(sh):
    """Seconds this shot is already visible before its cut (first half of the incoming transition)."""
    return sh.get("trans_len", DUR[sh.get("trans", "cut")]) / 2


def src_total(sh):
    """Seconds of source footage needed, including both transitions."""
    D = sh["t1"] - sh["t0"]
    return sh["src_len"] * (D + lead(sh) + .5) / D


def vkey(sh):
    return f"{sh['media']}_{sh['src_in']:.2f}_{src_total(sh):.2f}_{sh['src_fps']:g}"


SPEED = 110                                            # fastest camera travel, screen pixels per second


def view(ctx, sh, t):
    """The shot's picture, full screen, with its slow camera move."""
    m = ctx.media[sh["media"]]
    D = sh["t1"] - sh["t0"]
    u = clamp((t + lead(sh)) / (D + lead(sh) + .45))
    reg = sh.get("region")
    rx, ry, rw, rh = reg or (0, 0, 1, 1)
    X, Y, RW, RH = rx * m.w, ry * m.h, rw * m.w, rh * m.h
    asp = W / H
    cw = min(RW, RH * asp)
    fx, fy = (rx + rw / 2, ry + rh / 2) if reg else sh.get("focus") or (.5, .45)
    mo, amt = sh.get("motion", "push_in"), sh.get("amount", 1.)
    dz = min(.09, .018 * D) * amt                      # under 2 % per second: felt, not noticed
    z = {"push_in": 1 + dz * u, "pull_out": 1 + dz * (1 - u), "drift": 1.06, "tilt_up": 1.18, "tilt_down": 1.18}.get(mo, 1.)
    z = min(z, max(1.03, cw / W * 2.6))                # do not blow a small source up into mush
    cw2 = cw / z
    ch2 = cw2 / asp
    cx, cy = fx * m.w, fy * m.h
    faces = m.m.get("faces")
    if faces and not reg:                              # never cut through the top of a face
        a, b, c, d = faces[0]
        if d * m.h * 1.32 < ch2 * .8:
            cy = min(cy, (b - .32 * d) * m.h + ch2 / 2)
        if c * m.w * 1.3 < cw2:
            cx = clamp(cx, (a + c * 1.15) * m.w - cw2 / 2, (a - c * .15) * m.w + cw2 / 2)
    lim = lambda v, lo, hi: clamp(v, lo, hi) if hi >= lo else (lo + hi) / 2
    x0, x1, y0, y1 = X + cw2 / 2, X + RW - cw2 / 2, Y + ch2 / 2, Y + RH - ch2 / 2
    cx, cy = lim(cx, x0, x1), lim(cy, y0, y1)
    go = SPEED * D * cw2 / W                           # travel allowed in this shot, source pixels
    if mo in ("pan_l", "pan_r", "drift") and x1 > x0:
        w = min(x1 - x0, go * (.35 if mo == "drift" else 1))
        a = lim(cx - w / 2, x0, x1 - w)
        cx = a + w * (1 - u if mo == "pan_l" else u)
    elif mo in ("tilt_up", "tilt_down") and y1 > y0:
        w = min(y1 - y0, go)
        a = lim(cy - w / 2, y0, y1 - w)
        cy = a + w * (1 - u if mo == "tilt_up" else u)
    vid = None
    if m.kind == "video":
        rate = sh["src_len"] / D
        fi = 1 + max(0, t + lead(sh)) * rate * sh["src_fps"]
        k = vkey(sh)
        vid = m.vframe(k, int(fi + 1e-6))
        if rate < .98 and rate * sh["src_fps"] < 28 and fi % 1 > .08:   # slowed ordinary footage: smooth the gaps
            vid = mix(vid, m.vframe(k, int(fi) + 1), fi % 1)
    return m.crop(cx, cy, cw2, W, H, vid)


# ---------------------------------------------------------------- shapes for tags and reveals
@lru_cache(64)
def shape(kind, w, h):
    """Anti-aliased mask, uint8."""
    S = 2
    m = np.zeros((h * S, w * S), np.uint8)
    w2, h2 = w * S, h * S
    if kind == "rect":
        m[:] = 255
    elif kind == "round":
        r = int(min(w2, h2) * .06)
        cv2.rectangle(m, (r, 0), (w2 - r, h2), 255, -1); cv2.rectangle(m, (0, r), (w2, h2 - r), 255, -1)
        for x, y in ((r, r), (w2 - r - 1, r), (r, h2 - r - 1), (w2 - r - 1, h2 - r - 1)):
            cv2.circle(m, (x, y), r, 255, -1)
    elif kind == "arch":                               # multi-lobed temple arch
        n, r = 4, w2 * .5
        top = int(r * 1.02)
        cv2.rectangle(m, (0, top), (w2, h2), 255, -1)
        pts = []
        for i in range(181):
            a = math.pi * i / 180
            k = 1 - .055 * (1 - abs(math.cos(a * n)))
            pts.append([w2 / 2 - math.cos(a) * r * k, top - math.sin(a) * r * k - max(0, math.sin(a) - .93) * r * .9])
        cv2.fillPoly(m, [np.int32(pts)], 255)
    elif kind == "scallop":
        c, r = (w2 / 2, h2 / 2), .5
        a = np.linspace(0, 2 * math.pi, 720)
        k = 1 - .055 * (1 - np.abs(np.sin(a * 8)))
        cv2.fillPoly(m, [np.int32(np.stack([c[0] + np.cos(a) * w2 * r * k, c[1] + np.sin(a) * h2 * r * k], 1))], 255)
    elif kind == "ticket":
        m[:] = 255
        for x in (0, w2):
            cv2.circle(m, (x, h2 // 2), h2 // 6, 0, -1)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA)

# ---------------------------------------------------------------- transitions (A out, B in, p 0-1, centred on the beat)
# Both pictures stay full screen and keep their true colours: no flash, blur, tint, spin or coloured panels.
@lru_cache(1)
def grid_s():
    """Quarter-size grid: soft edges do not need full resolution."""
    yy, xx = np.mgrid[0:H // 4, 0:W // 4].astype(np.float32)
    return (xx + .5) / (W // 4), (yy + .5) / (H // 4)


def up(m): return cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)


def T_cut(c, a, b, p): return b
def T_dissolve(c, a, b, p): return mix(a, b, io(p))


def push(a, b, p, d):
    """The new picture pushes the old one out, eased at both ends."""
    v = d in "ud"
    L = H if v else W
    o = int(round(io(io(p)) * L))
    ab = (a, b) if d in "lu" else (b, a)
    o = o if d in "lu" else L - o
    f = np.concatenate(ab, 0 if v else 1)
    return f[o:o + L] if v else f[:, o:o + L]


def T_push_l(c, a, b, p): return push(a, b, p, "l")
def T_push_r(c, a, b, p): return push(a, b, p, "r")
def T_push_u(c, a, b, p): return push(a, b, p, "u")
def T_push_d(c, a, b, p): return push(a, b, p, "d")


def slide(a, b, q, v=False):
    """New page slides over while the old one drifts back a little."""
    L = H if v else W
    o = int((1 - q) * L)
    f = affine(a, 1, dy=-q * 130) if v else affine(a, 1, dx=-q * 130)
    if v:
        f[o:] = b[:L - o]
    else:
        f[:, o:] = b[:, :L - o]
    return f


def T_page(c, a, b, p): return slide(a, b, io(p))
def T_page_up(c, a, b, p): return slide(a, b, io(p), True)


def T_drape(c, a, b, p):
    """Wipe with a rippling edge, like a pallu drawn across."""
    x, y = grid_s()
    e = lerp(-.12, 1.12, io(p)) + .045 * np.sin(y * 9 + p * 5) + .02 * np.sin(y * 23 - p * 6)
    return mixmask(b, a, up(np.clip((x - e) * 30 + .5, 0, 1)))


def T_diagonal(c, a, b, p):
    """Soft diagonal wipe."""
    x, y = grid_s()
    return mixmask(a, b, up(np.clip((lerp(-.15, 1.15, io(p)) - (x * .8 + y * .5) / 1.3) * 9 + .5, 0, 1)))


def T_doors(c, a, b, p):
    """The old picture parts in the middle and slides away."""
    o = int(io(p) * W / 2)
    f = b.copy()
    f[:, :W // 2 - o] = a[:, o:W // 2]
    f[:, W // 2 + o:] = a[:, W // 2:W - o]
    return f


def maskgrow(a, b, p, kind):
    q = io(p) ** 1.3
    s = lerp(.02, 2.7, q)
    r = 1.45 if kind == "arch" else 1
    w, h = int(W * s), int(W * s * r)
    m = shape(kind, 540, int(540 * r))
    M = np.float32([[w / m.shape[1], 0, W / 2 - w / 2], [0, h / m.shape[0], H * .46 - h * (.5 if kind != "arch" else .55)]])
    k = cv2.warpAffine(m, M, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32) / 255
    return mixmask(a, b, np.maximum(k, clamp((p - .8) / .2)))  # corners are always closed at the end


def T_arch(c, a, b, p): return maskgrow(a, b, p, "arch")
def T_iris(c, a, b, p): return maskgrow(a, b, p, "scallop")


def T_slats(c, a, b, p):
    f, n = a.copy(), 6
    for i in range(n):
        x0, x1 = i * W // n, (i + 1) * W // n
        k = int((x1 - x0) * io(clamp(p * 1.5 - i * .5 / n)))
        f[:, x0:x0 + k] = b[:, x0:x0 + k]
    return f


def T_blocks(c, a, b, p):
    """Checked (kattam) reveal."""
    f, s = a.copy(), 216
    for j in range(0, H, s):
        for i in range(0, W, s):
            k = clamp(p * 2.2 - ((i / W + j / H) / 2) * 1.2)
            if k > 0:
                q = int(s * io(k) / 2)
                cy, cx = j + s // 2, i + s // 2
                y0, y1, x0, x1 = max(0, cy - q), min(H, cy + q), max(0, cx - q), min(W, cx + q)
                f[y0:y1, x0:x1] = b[y0:y1, x0:x1]
    return f


TRANS = {k[2:]: v for k, v in list(globals().items()) if k.startswith("T_")}
DUR = dict(cut=0, dissolve=.8, push_l=.6, push_r=.6, push_u=.65, push_d=.65, page=.75, page_up=.75, drape=.9, diagonal=.85, doors=.8, arch=.9, iris=.8, slats=.8, blocks=.8)


# ---------------------------------------------------------------- text sprites
class Text:
    """One text element: rasterised once, animated by cheap per-cluster lookups."""

    def __init__(s, d, pal, fonts):
        s.d = d
        chain = tuple(d.get("font") or fonts["display"])
        sz, tr = d["size"], d.get("track", 0.)
        maxw = d.get("maxw", 900)
        lines, sz = T.fit(d["text"], chain, sz, maxw, d.get("lines", 2), tr)
        s.size, s.lines = sz, lines
        A, C, n, pad = T.block(tuple(lines) if False else lines, chain, sz, d.get("align", "center"), tr)
        if d.get("strike"):                             # old price, crossed out
            y = A.shape[0] // 2 + int(sz * .06)
            cv2.line(A, (pad - 8, y + int(sz * .1)), (A.shape[1] - pad + 8, y - int(sz * .1)), 255, max(3, int(sz * .07)), cv2.LINE_AA)
        k = int(round(sz * T.THIN.get(chain[0], 0)))
        if k:
            e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k + 1, k + 1))
            A, C = cv2.dilate(A, e), cv2.dilate(C, e)
        s.n = n
        col = pal.get(d.get("color", "ink"), d.get("color", "#ffffff"))
        col = col if col.startswith("#") else "#ffffff"
        deco = d.get("deco")
        px = py = 0
        edge = pad                                      # empty margin inside the sprite
        if deco:
            th, tw = A.shape[0] - 2 * pad, A.shape[1] - 2 * pad
            BW, BH = tw + int(sz * 1.1), th + int(sz * .7)
            kind = dict(chip="round", ticket="ticket", tag="round", box="rect")[deco]
            if deco == "ticket":
                BW += int(sz * .6)
            bh, bw = max(BH, A.shape[0]), max(BW, A.shape[1])
            s.rgb = np.empty((bh, bw, 3), np.float32); s.rgb[:] = bgr(pal.get(d.get("fill", "accent"), d.get("fill", "#000000")))
            al = np.zeros((bh, bw), np.uint8)
            bx, by = (bw - BW) // 2, (bh - BH) // 2
            al[by:by + BH, bx:bx + BW] = shape(kind, BW, BH)
            if deco == "ticket":              # inner line
                iw, ih = BW - 30, BH - 30
                ring = np.zeros((bh, bw), np.uint8)
                o, i2 = shape("rect", iw, ih), shape("rect", iw - 8, ih - 8)
                r = o.copy(); r[4:4 + ih - 8, 4:4 + iw - 8] = cv2.subtract(o[4:4 + ih - 8, 4:4 + iw - 8], i2)
                ring[(bh - ih) // 2:(bh - ih) // 2 + ih, (bw - iw) // 2:(bw - iw) // 2 + iw] = r
                ring[:, : bw // 2 - iw // 2 + 40] = ring[:, bw // 2 + iw // 2 - 40:] = 0
                a = ring[..., None] / 255. * .7
                s.rgb = s.rgb * (1 - a) + bgr(col) * a
            edge = bx
            px, py = (bw - A.shape[1]) // 2, (bh - A.shape[0]) // 2
            r = s.rgb[py:py + A.shape[0], px:px + A.shape[1]]
            a = A[..., None] / 255.
            r[:] = r * (1 - a) + bgr(col) * a
            s.a, s.C, s.back = al, None, None
            s.n = 1
        else:
            s.rgb, s.a, s.C = bgr(col), A, C
            s.back = None
            if d.get("stroke"):
                k = int(d["stroke"])
                s.back = (bgr(pal.get(d.get("stroke_color", "bg"), "#000000")), cv2.dilate(A, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1,) * 2)), 0, 1.)
            elif d.get("shadow", True):
                k = max(7, int(sz * .07)) | 1           # shadow hugs the letters, the fabric around them stays clean
                g = cv2.GaussianBlur(cv2.dilate(A, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))), (0, 0), max(3.5, sz * .055))
                s.back = (np.zeros(3), np.clip(g.astype(np.float32) * 2, 0, 255).astype(np.uint8), max(1, int(sz * .02)), d.get("shadow_a", .8))
                s.Cb = cv2.dilate(C, np.ones((int(sz * .28) | 1,) * 2, np.uint8))
        s.h, s.w = s.a.shape
        al = d.get("align", "center")
        s.x = d["x"] - (s.w / 2 if al == "center" else edge if al == "left" else s.w - edge)
        s.y = d["y"] - pad if d.get("valign", "top") == "top" else d["y"] - s.h / 2
        s.pad = pad

    def box(s):
        """Ink box on the canvas (used by layout checks)."""
        ys, xs = np.where(s.a > 40)
        return [s.x + xs.min(), s.y + ys.min(), s.x + xs.max(), s.y + ys.max()]

    def draw(s, f, t):
        d = s.d
        T0, T1 = d["t0"], d["t1"]
        if t < T0 or t > T1:
            return
        q, r = t - T0, T1 - t
        an, a, x, y, sc, rot = d.get("anim", "fade_up"), 1., s.x, s.y, 1., d.get("rot", 0)
        lut = None
        if an == "fade_up":
            k = out3(q / .5); a, y = k, y + (1 - k) * 46
        elif an == "letters":
            lut = np.clip((q - np.arange(s.n + 1) * min(.045, .8 / s.n)) / .22, 0, 1); y += (1 - out3(q / .5)) * 18
        elif an == "words":
            lut = np.clip((q - (np.arange(s.n + 1) // 5) * .14) / .12, 0, 1)
        elif an == "pop":
            sc = back(q / .5, 1.1); a = clamp(q / .08)
        elif an == "track":
            k = out3(q / 1.1); sc = lerp(1.09, 1, k); a = clamp(q / .6)
        if d.get("out", True) and r < .25:
            a *= clamp(r / .25)
        al, C, rgb = s.a, s.C, s.rgb
        bk = s.back
        wipe = None
        if an in ("write", "rise") and q < 1.2:
            if an == "write":
                e = out3(q / .9) * 1.15
                wipe = np.clip((e - np.linspace(0, 1, s.w, dtype=np.float32)) / .12, 0, 1)[None]
                al = (al * wipe).astype(np.uint8)
            else:                                       # lines come up from behind an edge
                k = out5(q / .6); o = int((1 - k) * s.h)
                z = np.zeros_like(al)
                if o < s.h:
                    z[o:] = al[:s.h - o]
                al = z
                if bk:
                    zb = np.zeros_like(bk[1])
                    if o < s.h:
                        zb[o:] = bk[1][:s.h - o]
                    bk = (bk[0], zb, bk[2], bk[3])
                if rgb.ndim == 3:
                    rgb = np.roll(rgb, o, 0)
                a *= clamp(q / .1)
        if lut is not None and C is not None and lut[-1] < 1:
            al = (al * lut[C].astype(np.float32)).astype(np.uint8)
            if bk and bk[1] is s.back[1] and hasattr(s, "Cb"):   # each letter brings its own shadow
                bk = (bk[0], (bk[1] * lut[s.Cb].astype(np.float32)).astype(np.uint8), bk[2], bk[3])
        if a <= 0:
            return
        if sc != 1 or rot:
            g = int(max(s.w, s.h) * max(sc, 1) * (1.15 if rot else 1)) + 8
            gw, gh = (g, g) if rot else (int(s.w * max(sc, .02)) + 2, int(s.h * max(sc, .02)) + 2)
            M = cv2.getRotationMatrix2D((s.w / 2, s.h / 2), rot, max(sc, .02))
            M[:, 2] += (gw - s.w) / 2, (gh - s.h) / 2
            wp = lambda im, b=cv2.BORDER_CONSTANT: cv2.warpAffine(im, M, (gw, gh), flags=cv2.INTER_LINEAR, borderMode=b)
            al = wp(al)
            if rgb.ndim == 3:
                rgb = wp(rgb.astype(np.float32), cv2.BORDER_REPLICATE)
            if bk:
                bk = (bk[0], wp(bk[1]), bk[2], bk[3])
            x, y = x + (s.w - gw) / 2, y + (s.h - gh) / 2
        if bk:
            b = bk[1].astype(np.float32) / 255 * (a * bk[3])
            if wipe is not None and b.shape[1] == wipe.shape[1]:
                b = b * wipe
            over(f, bk[0], b, x + bk[2], y + bk[2])
        over(f, rgb, al.astype(np.float32) / 255 * a if a < 1 else al, x, y)


# ---------------------------------------------------------------- the frame
class Ctx:
    def __init__(s, plan, work):
        s.plan, s.pal, s.fonts = plan, plan["style"]["palette"], plan["style"]["fonts"]
        s.media = {m["id"]: Media(m, Path(work) / "cache") for m in plan["media"]}
        s.texts = [Text(d, s.pal, s.fonts) for d in plan["texts"]]


def picture(ctx, t):
    """The full-screen picture at time t, before any words."""
    S = ctx.plan["shots"]
    i = max(k for k, s in enumerate(S) if s["t0"] <= t + 1e-6)
    for a, b in ((i, i + 1), (i - 1, i)):               # inside the overlap around a cut?
        if a < 0 or b >= len(S):
            continue
        d, c = 2 * lead(S[b]), S[b]["t0"]
        if d and c - d / 2 <= t < c + d / 2:
            return TRANS[S[b].get("trans", "cut")](ctx, view(ctx, S[a], t - S[a]["t0"]), view(ctx, S[b], t - c), (t - (c - d / 2)) / d)
    return view(ctx, S[i], t - S[i]["t0"])


def frame(ctx, n):
    f = picture(ctx, n / FPS)
    f = f if f.flags.writeable and f.flags.c_contiguous else np.ascontiguousarray(f).copy()
    for x in ctx.texts:
        x.draw(f, n / FPS)
    return f
