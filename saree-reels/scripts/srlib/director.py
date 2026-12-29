"""Turns song + media + brief into an edit plan.

Every shot is full screen, slow and unfiltered in all six styles. The styles differ in type, where and how words
arrive, transitions, camera moves, pace, price tag and story order.
"""
import colorsys, datetime, math, random, re
from pathlib import Path
from . import engine as E
from .common import FPS, SAFE, H, W, home, load, save

MIN_SHOT = 2.0                                         # a customer needs this long to look at a saree
# len: shot length in seconds for energetic..calm songs, then snapped to beats
TEMPLATES = {
 "temple": dict(
    about="Silk, bridal, classical. Slowest camera, arch-shaped and diagonal reveals, carved Roman type.",
    len=(3.0, 4.0), trans=("arch", "diagonal", "dissolve", "doors"), lift="arch",
    motions=("push_in", "tilt_up", "pull_out", "tilt_down"), anim=("track", "letters", "write"), price=("ticket", "line"), place=("center",), look="rich",
    fonts=((("cinzel", "tiro"), ("marcellus", "catamaran_l")), (("marcellus", "notoserif"), ("cormorant", "tiro")), (("cormorant", "arima"), ("marcellus", "catamaran_l"))),
    fit=dict(calm=1.0, medium=.5, energetic=-.6, classical=2.2, soft=.6, words=r"bridal|wedding|kalyan|muhurt|silk|pattu|kanch|kanji|temple|koorai|traditional|திருமண|பட்டு|கோயில்|கல்யாண")),
 "beatdrop": dict(
    about="Kuthu, dance, sale, new arrivals. Straight cuts and pushes exactly on the beat, heavy poster type.",
    len=(2.1, 2.9), trans=("cut", "push_l", "push_r", "push_u", "push_d"), lift="push_u",
    motions=("push_in", "pull_out", "drift"), anim=("words", "rise", "pop"), price=("box", "tag"), place=("center", "left"), look="bold",
    fonts=((("anton", "anek"), ("dmsans_b", "anek")), (("bebas", "coiny"), ("poppins", "baloo")), (("syne", "anek"), ("dmsans_b", "catamaran"))),
    fit=dict(calm=-1.5, medium=.3, energetic=1.6, dance=1.0, words=r"sale|offer|party|dance|kuthu|new arrival|festival|mass|தள்ளுபடி|குத்து")),
 "magazine": dict(
    about="Clean fashion-magazine feel. Pages slide over each other, big serif type set to the left.",
    len=(2.6, 3.6), trans=("page", "page_up", "slats", "cut"), lift="page",
    motions=("push_in", "pull_out", "drift", "tilt_down"), anim=("rise", "write"), price=("line", "box"), place=("left",), look="light",
    fonts=((("bodoni", "notoserif"), ("dmsans", "catamaran_l")), (("playfair", "tiro"), ("dmsans", "anek_l")), (("italiana", "arima"), ("dmsans", "catamaran_l"))),
    fit=dict(calm=.5, medium=1.0, energetic=0, soft=.6, instrumental=.7, words=r"linen|office|designer|minimal|premium|elegant|organza|chiffon")),
 "scrapbook": dict(
    about="Personal, warm. Handwriting that writes itself, straight cuts and pages turning upward.",
    len=(2.5, 3.5), trans=("cut", "page_up", "drape", "dissolve"), lift="page_up",
    motions=("push_in", "drift", "pull_out"), anim=("write", "fade_up"), price=("tag", "ticket"), place=("left", "center"), look="light",
    fonts=((("caveat", "kavivanar"), ("caveat", "kavivanar")), (("dancing", "arima"), ("caveat", "kavivanar")), (("kaushan", "kavivanar"), ("poppins", "catamaran_l"))),
    fit=dict(calm=.7, medium=1.0, energetic=-.4, vocal=.5, soft=.5, words=r"cotton|handloom|daily|casual|love|memory|gift|amma|mother|காதல்|அம்மா|பருத்தி")),
 "colourpop": dict(
    about="Festive, playful. Scalloped, checked and door reveals, round springy type, tags in the saree's colours.",
    len=(2.2, 3.1), trans=("iris", "blocks", "doors", "slats", "push_l"), lift="iris",
    motions=("push_in", "pull_out", "drift"), anim=("pop", "rise"), price=("ticket", "tag"), place=("center",), look="colour",
    fonts=((("rozha", "coiny"), ("poppins", "baloo")), (("yatra", "baloo"), ("poppins", "catamaran")), (("abril", "coiny"), ("dmsans_b", "anek"))),
    fit=dict(calm=-.6, medium=1.0, energetic=.9, film=.6, words=r"pongal|diwali|deepavali|festive|kids|colou?r|budget|fancy|பொங்கல்|தீபாவளி")),
 "cinema": dict(
    about="Film-like. Close fabric details that dissolve slowly into the full look, small elegant type.",
    len=(3.0, 4.2), trans=("dissolve", "drape", "diagonal"), lift="dissolve",
    motions=("push_in", "tilt_up", "drift", "pull_out"), anim=("letters", "track", "fade_up"), price=("line", "chip"), place=("center", "left"), look="rich",
    fonts=((("cormorant", "tiro"), ("gilda", "catamaran_l")), (("gilda", "arima"), ("dmsans", "catamaran_l")), (("playfair_i", "notoserif"), ("dmsans", "anek_l"))),
    fit=dict(calm=1.1, medium=.7, energetic=-.5, vocal=.8, soft=.9, words=r"romantic|story|melody|georgette|evening|reception|காதல்|மெலடி")),
}
ARCS = ("reveal", "hero_first", "price_tease", "details_tour")


# ---------------------------------------------------------------- history: what earlier reels looked like
def hist_path(): return home() / "history.json"


def history(): return load(hist_path(), [])


def recipe_distance(a, b):
    ks = ("template", "arc", "fonts", "price", "anim", "accent", "place")
    return sum(a.get(k) != b.get(k) for k in ks) / len(ks) * .7 + .3 * (1 - len(set(a.get("trans", [])) & set(b.get("trans", []))) / max(1, len(set(a.get("trans", [])) | set(b.get("trans", [])))))


def remember(plan, out):
    h = [x for x in history() if x["out"] != str(out)]
    h.append(dict(plan["recipe"], out=str(out), date=datetime.date.today().isoformat(), name=plan["brief"].get("name", ""), song=Path(plan["song"]["file"]).name if plan.get("song") else "", song_start=plan["song"]["start"] if plan.get("song") else 0,
                  hook=plan["brief"].get("hook", ""), rhythm=[round(s["t1"] - s["t0"], 1) for s in plan["shots"]]))
    save(hist_path(), h[-200:])


# ---------------------------------------------------------------- choosing
def rank(song, brief, hist):
    text = " ".join(str(brief.get(k, "")) for k in ("name", "name_ta", "fabric", "occasion", "mood", "hook", "notes"))
    hi = song.get("hints", {})
    out = []
    last = [x["template"] for x in hist[-3:]]
    for n, T in TEMPLATES.items():
        f = T["fit"]
        s = f.get(brief.get("feel") or song.get("feel", "medium"), 0)
        s += f.get(song.get("type"), 0)
        s += sum(f[k] * min(1, hi.get(k, 0) * 4) for k in ("classical", "film", "dance", "soft") if k in f)
        why = [song.get("feel", "medium") + " song", song.get("type", "")]
        if re.search(f["words"], text, re.I):
            s += 1.2
            why.append("suits the brief")
        s -= .25 * sum(x["template"] == n for x in hist[-10:])
        used = n in last
        if used:
            s -= 100
            why.append("used in the last 3 reels")
        out.append(dict(template=n, score=round(s, 2), blocked=used, why=", ".join(w for w in why if w)))
    return sorted(out, key=lambda x: -x["score"])


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def contrast(a, b):
    x, y = sorted((lum(a), lum(b)))
    return (y + .05) / (x + .05)


def hls(h): return colorsys.rgb_to_hls(*[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def mk(h, l, s): return "#%02x%02x%02x" % tuple(int(round(255 * v)) for v in colorsys.hls_to_rgb(h % 1, min(1, max(0, l)), min(1, max(0, s))))


def colours(look, fabric, accent):
    """Design colours come from the saree so every reel gets its own, with readable contrast enforced."""
    h, l, s = hls(fabric)
    s = min(max(s, .25 if s > .08 else s), .75)
    gold = {"zari": "#d9a441", "antique": "#c08a3e", "champagne": "#e6cf9c", "copper": "#cf7f4b", "leaf": "#e2b93b"}[accent]
    if look == "rich":
        p = dict(bg=mk(h, .10, s * .8), panel=mk(h, .17, s * .8), ink="#fbf3e2", accent=gold, accent2=mk(h, .45, s))
    elif look == "light":
        p = dict(bg=mk(h, .945, .32), panel=mk(h, .87, .30), ink=mk(h, .13, min(s, .5)), accent=mk(h, .30, s), accent2=gold)
    elif look == "bold":
        p = dict(bg=mk(h, .09, s * .5), panel=mk(h, .16, s * .6), ink="#ffffff", accent=dict(zari="#ffd21f", antique="#ff7a1a", champagne="#f7f1e1", copper="#ff4f5e", leaf="#c8f02e")[accent], accent2=gold)
    else:
        q = h + dict(zari=.5, antique=.42, champagne=.58, copper=.33, leaf=.67)[accent]
        p = dict(bg=mk(h, .30, max(s, .5) if s > .08 else s), panel=mk(q, .26, .55), ink="#fff8e7", accent=mk(q, .66, .85), accent2=gold)
    p["on_accent"] = max(("#ffffff", "#1a1210"), key=lambda c: contrast(c, p["accent"]))
    p["light"], p["dark"], p["fabric"] = "#fffaf0", "#17100d", mk(h, min(max(l, .22), .5), s)
    if contrast(p["ink"], p["bg"]) < 4.5:
        p["ink"] = max(("#fffaf0", "#17100d"), key=lambda c: contrast(c, p["bg"]))
    return p


def body_colour(p):
    """The saree's body colour. Gold zari often covers more area but is not what the saree is 'called'."""
    def s(i):
        h, l, sat = hls(p[i])
        return (1 - .16 * i) * (.35 + sat) * (.45 if .07 < h < .19 and sat < .75 else 1) * (.5 if l < .1 or l > .9 else 1)
    return p[max(range(len(p)), key=s)]

def make_recipe(name, rnd):
    T = TEMPLATES[name]
    c = rnd.choice
    return dict(template=name, arc=c(ARCS), fonts=rnd.randrange(3), price=c(T["price"]), anim=c(T["anim"]), place=c(T["place"]),
                accent=c(("zari", "antique", "champagne", "copper", "leaf")), trans=sorted(rnd.sample(T["trans"], 3)))


# ---------------------------------------------------------------- shots
def widen(box, m, px=720):
    """Grow a close-up box to a 9:16 shape with enough pixels for the full screen, staying inside the picture."""
    x, y, w, h = box[0] * m["w"], box[1] * m["h"], box[2] * m["w"], box[3] * m["h"]
    nw = min(max(w, h * 9 / 16, px), m["w"], m["h"] * 9 / 16)
    top = 0
    for f in m["faces"]:                                            # a close-up starts below the chin, never across a face
        chin = (f[1] + f[3] * 1.12) * m["h"]
        if y + h / 2 > chin and f[0] * m["w"] < x + w / 2 + nw / 2 and (f[0] + f[2]) * m["w"] > x + w / 2 - nw / 2:
            top = max(top, min(chin, y))
    nw = min(nw, max(w, (m["h"] - top) * 9 / 16))
    nh = nw * 16 / 9
    x = min(max(0, x + w / 2 - nw / 2), m["w"] - nw)
    y = max(0, min(max(top, y + h / 2 - nh / 2), m["h"] - nh))
    return [round(v, 4) for v in (x / m["w"], y / m["h"], nw / m["w"], nh / m["h"])]


def looks(media, brief):
    """Every usable view of the material: whole pictures, close-up regions, best clip moments."""
    info, L = brief.get("media", {}), []
    for m in media:
        b = info.get(m["file"]) or info.get(m["id"]) or {}
        role = b.get("role", "full")
        if role == "skip":
            continue
        f = m["faces"][0] if m["faces"] else None
        foc = b.get("focus") or ([round(f[0] + f[2] / 2, 3), round(min(.6, f[1] + f[3] * 1.9), 3)] if f else [.5, .48])
        q = b.get("score", 1.) - .3 * ("soft/blurry" in m["warnings"]) - .25 * ("low resolution" in m["warnings"]) - .2 * ("dark" in m["warnings"])
        kind = "full" if role in ("full", "hero", "group", "model", "flatlay") else "detail"
        base = dict(media=m["id"], focus=foc, label=b.get("label", ""), q=q + (.5 if role == "hero" else 0), role=role)
        if m["kind"] == "video":
            seg = [[a, z, 1.2] for a, z in b["best"]] if b.get("best") else m["best"] or [[0, m["duration"], 1]]
            for a, z, s in seg:
                k = [0.] + m.get("cuts", []) + [m["duration"]]      # stay between hard cuts already in the clip
                lo = max(x for x in k if x <= a + .3); hi = min([x for x in k if x > max(lo, a) + .3] or [m["duration"]])
                L.append(dict(base, kind=kind, src=[a, z], room=[lo + (.05 if lo else 0), hi - .08], q=base["q"] + .15 + .1 * min(2, s)))
        else:
            L.append(dict(base, kind=kind))
            for d in b.get("details", [] if kind == "detail" else [dict(box=x) for x in m["details"]]):
                x = widen(d["box"], m) if d.get("label") or b.get("details") else d["box"]
                if x[2] * m["w"] >= 600:                            # it has to fill the screen and stay crisp
                    L.append(dict(base, kind="detail", region=x, label=d.get("label", ""), q=q + (.25 if d.get("label") else 0), role=d.get("label") or "detail"))
    if not L:
        raise SystemExit("ERROR: every file is marked skip; nothing left to edit.")
    return L


def grid_points(song, start, dur):
    b = [x - start for x in song.get("beats", []) if -.05 < x - start < dur]
    if song.get("beat_confidence", 0) < .3 or len(b) < 6:      # free-tempo alapana: follow the accents instead
        b = [x - start for x in song.get("accents", []) if 0 <= x - start < dur]
    d = {round(x - start, 3) for x in song.get("downbeats", [])}
    return [(x, round(x, 3) in d) for x in b]

def cuts(T, song, start, dur, card, lift, rnd):
    """Few, long shots. Cuts sit on beats; the lift of the song gets one if it fits."""
    g = grid_points(song, start, dur)
    dr = min(1, max(0, (song.get("drive", .5) - .25) / .5))
    lo, hi = T["len"]
    base = hi + (lo - hi) * dr
    snap = lambda t, a, z: min(((abs(x - t) - (.22 if d else 0), x) for x, d in g if a <= x <= z), default=(0, t))[1]
    end = snap(dur - card, dur - card - .6, dur - card + .4)
    lift = snap(lift, lift - .3, lift + .3) if lift else None
    c = [0.]
    while True:
        want = max(2.2, base * rnd.choice((.92, 1., 1.1)))
        rem = end - c[-1]
        if rem < max(want * 1.35, 2 * MIN_SHOT):
            break
        n = snap(c[-1] + want, c[-1] + max(MIN_SHOT, want * .8), c[-1] + want * 1.25)
        if rem < want * 2.2:                                        # share what is left evenly
            n = snap(c[-1] + rem / 2, c[-1] + MIN_SHOT, end - MIN_SHOT)
        elif lift and MIN_SHOT <= lift - c[-1] <= want * 1.4 and n > lift - MIN_SHOT and end - lift > MIN_SHOT:
            n = lift
        c.append(n)
    return [round(x * FPS) / FPS for x in c + [end, dur]], lift


def pick(L, want, used, prev, rnd, D, last=False):
    def s(k):
        o = L[k]
        v = o["q"] + (1.4 if o["kind"] == want else 0) - 1.6 * used.get(k, 0) + rnd.random() * .25
        if last:                                                    # end on the best full picture even if it was shown
            v += 1.6 * used.get(k, 0) + (1.2 if o["role"] == "hero" else 0)
        if o.get("room"):                                           # clip too short for a slow shot
            v -= 2 * max(0, 1 - (o["room"][1] - o["room"][0]) / (D * .9))
        v -= .5 * sum(p["media"] == o["media"] for p in prev)
        if prev:
            v -= 1.5 * (o["media"] == prev[-1]["media"]) + 3 * (o is prev[-1])
            v -= .5 * (len(prev) > 1 and o["media"] == prev[-2]["media"])
        return v
    k = max(range(len(L)), key=s)
    used[k] = used.get(k, 0) + 1
    return L[k]

ZONE = dict(low=(1080, 1390), high=(285, 560))


def face_in(shots, media, y0, y1):
    """Does any face land in this band at any time? Uses the real framing at the start, middle and end of each shot."""
    for sh in shots:
        m = next(x for x in media if x["id"] == sh["media"])
        if not m["faces"] or sh.get("region"):
            continue
        cw = min(m["w"], m["h"] * 9 / 16)
        for z in (1., 1.09):
            ch = cw / z * 16 / 9
            f0 = m["faces"][0]
            cy = min(sh["focus"][1] * m["h"], (f0[1] - .32 * f0[3]) * m["h"] + ch / 2)
            cy = min(max(cy, ch / 2), m["h"] - ch / 2)
            for f in m["faces"]:
                a, b = ((f[1] * m["h"] - cy) / ch + .5) * H, (((f[1] + f[3]) * m["h"] - cy) / ch + .5) * H
                if b > y0 - 20 and a < y1 + 20 and b - a > 60:
                    return True
    return False


def make(song, media, brief, template=None, seed=None, dur=None, start=None):
    hist = history()
    rk = rank(song or dict(feel="medium", type=""), brief, hist)
    name = template or rk[0]["template"]
    if name not in TEMPLATES:
        raise SystemExit(f"ERROR: unknown template '{name}'. Choose from: {', '.join(TEMPLATES)}")
    T = TEMPLATES[name]
    seed = seed if seed is not None else random.SystemRandom().randrange(10 ** 6)
    # of many random recipes keep the one least like recent reels (this very product's earlier drafts do not count)
    cand = [make_recipe(name, random.Random(seed * 100 + i)) for i in range(60)]
    if brief.get("arc"):
        for r in cand:
            r["arc"] = brief["arc"]
    rec = max(cand, key=lambda r: min([recipe_distance(r, h) - .02 * k for k, h in enumerate(reversed(hist[-15:]))] or [1]))
    rnd = random.Random(seed)

    win = (song or {}).get("windows") or [dict(start=0., lift=5.)]
    sung = Path(song["file"]).name if song else ""                  # same song again: take a part not used yet
    old = [x.get("song_start", -99) for x in hist if x.get("song") == sung]
    fresh = [w for w in win if all(abs(w["start"] - o) > 8 for o in old)] or win
    w0 = next((w for w in fresh if w.get("phrase_start")), fresh[0])
    st = float(start if start is not None else brief.get("song_start", w0["start"]))
    n_media = sum((brief.get("media", {}).get(m["file"]) or {}).get("role") != "skip" for m in media)
    dur = float(dur or brief.get("duration") or min(30, max(15, 3.2 * n_media + 3)))   # time to see every picture slowly
    if song:
        dur = min(dur, song["duration"] - st)
        db = [d - st for d in song["downbeats"] if dur - 1.6 < d - st <= min(dur + 1, song["duration"] - st)]
        if db:
            dur = min(db, key=lambda x: abs(x - dur))             # end on a bar so the loop feels natural
    if not 6 <= dur <= 90:
        raise SystemExit(f"ERROR: the reel would be {dur:.1f}s. Use 6-90 s; check song start and song length.")
    dur = round(dur * FPS) / FPS
    lift = next((w["lift"] - st for w in win if w["start"] == st), None)
    lift = lift if lift and 1.5 < lift < dur * .55 else None
    card = min(3.4, max(2.6, dur * .16))
    C, lift = cuts(T, song or {}, st, dur, card, lift, rnd)
    L, used, shots, prev = looks(media, brief), {}, [], []
    n = len(C) - 2
    want = {"reveal": lambda i, t: "detail" if i == 0 else ("full", "full", "detail")[(i - 1) % 3],
            "hero_first": lambda i, t: "full" if i == 0 else ("detail", "full")[i % 2],
            "price_tease": lambda i, t: ("full", "detail")[i % 2],
            "details_tour": lambda i, t: "full" if i in (0, n - 1) else ("detail", "detail", "detail", "full")[i % 4]}[rec["arc"]]
    bt = grid_points(song or {}, st, dur)
    for i in range(n + 1):
        t0, t1 = C[i], C[i + 1]
        D, last = t1 - t0, i == n
        o = pick(L, "full" if last else want(i, t0), used, prev, rnd, D, last)
        prev.append(o)
        m = next(x for x in media if x["id"] == o["media"])
        sh = dict(t0=t0, t1=t1, media=o["media"], focus=o["focus"], label=o["label"])
        if o.get("region"):
            sh["region"] = o["region"]
        mo = rnd.choice([x for x in T["motions"] if not shots or x != shots[-1]["motion"]])
        if "tilt" in mo and (last or D < 2.4 or o.get("region") or m["kind"] == "video" or m["h"] < 1700 or m["faces"]):
            mo = "push_in"
        if m["w"] / m["h"] > .95 and not o.get("region") and m["kind"] == "photo":   # too wide for the screen: travel across it
            mo = rnd.choice(("pan_l", "pan_r"))
        if last and "pan" not in mo:
            mo = "push_in"
        sh["motion"] = mo
        if i:
            tr = rnd.choice([x for x in rec["trans"] if x != shots[-1].get("trans")])
            if lift and abs(t0 - lift) < .05:                       # the style's signature move goes on the lift
                tr = T["lift"]
            sh["trans"], sh["trans_len"] = tr, E.DUR[tr]
        if m["kind"] == "video":
            a, _ = o["src"]
            lo, hi = o["room"]
            rate = .5 if m["fps"] >= 50 and name in ("temple", "cinema") else 1.   # 60 fps footage gives true slow motion
            span = D + E.lead(sh) + .5
            rate = max(.4, min(rate, (hi - lo) / span))             # short clip: slower, never faster
            a = max(lo, min(a, hi - span * rate))
            sh.update(src_in=round(a, 2), src_len=round(D * rate, 3), src_fps=min(60, round(m["fps"])) if m["fps"] > 0 else 30)
        shots.append(sh)

    pal_src = next((x for x in media if x["id"] == (max((o for o in L if o["kind"] == "full"), key=lambda o: o["q"], default=L[0]))["media"]))
    fabric = brief.get("fabric_colour") or body_colour(pal_src["palette"])
    pal = colours(T["look"], fabric, rec["accent"])
    disp, body = T["fonts"][rec["fonts"]]
    plan = dict(version=1, template=name, seed=seed, duration=dur, recipe=rec, brief=brief, media=media, shots=shots, ranking=rk,
                song=dict(file=song["file"], start=round(st, 3), gain_lufs=-14) if song else None,
                style=dict(palette=pal, fonts=dict(display=list(disp), body=list(body))))
    plan["texts"] = words(plan, rec, lift)
    return plan


# ---------------------------------------------------------------- words
def money(v):
    """4999, 'Rs. 4,999/-', '₹4999.00' -> ₹4,999 (Indian grouping). Anything else ('From 999', '999-1499') is kept as typed."""
    s = str(v).strip()
    m = re.fullmatch(r"(?i)\s*(?:rs\.?|inr|₹|ரூ\.?|ரூபாய்)?\s*(\d[\d,]*)(?:\.(\d{1,2}))?\s*(?:/-|/=|/|rs\.?|inr|rupees|ரூபாய்)?\s*", s)
    if not m:
        return re.sub(r"(?i)\brs\.?\s*(?=\d)", "₹", s)
    a = m[1].replace(",", "")
    if len(a) > 3:
        h, t = a[:-3], a[-3:]
        a = ",".join(re.findall(r"\d{1,2}(?=(?:\d\d)*$)", h)) + "," + t
    return "₹" + a + (f".{m[2]}" if m[2] and int(m[2]) else "")


def words(plan, rec, lift):
    """Short words in one compact block that keeps off faces. They sit straight on the picture: nothing darkens the saree."""
    S, b, media, name = plan["shots"], plan["brief"], plan["media"], plan["template"]
    fonts, left = plan["style"]["fonts"], rec["place"] == "left"
    tx, end = [], S[-1]["t0"]
    mw, x = 800, SAFE["x0"] + 16 if left else W // 2

    def snap(t):                                                    # words change on a cut
        return min([s["t0"] for s in S], key=lambda q: abs(q - t))

    def put(items, a, z, zone=None, card=False):
        """Stack items (text, size, font, extra) at the bottom or top of the shots they cover."""
        sh = [s for s in S if s["t1"] > a + .1 and s["t0"] < z - .1]
        y0, y1 = zone or ZONE["low"]
        if face_in(sh, media, y0, y1) and not face_in(sh, media, *ZONE["high"]):
            y0, y1 = ZONE["high"]
        gap, fit = 24, []
        for text, size, font, ex in items:
            ch = tuple(fonts[font])
            ln, sz = E.T.fit(text, ch, size, mw - (int(size * 1.7) if ex.get("deco") else 0), ex.get("lines", 2), ex.get("track", 0))
            hh = sum(sum(E.T.line(l, ch, sz)[2:]) for l in ln) + sz * .12 * (len(ln) - 1) + (sz * .7 if ex.get("deco") else 0)
            fit.append([text, sz, font, ex, hh])
        tot, gaps = sum(f[4] for f in fit), gap * (len(fit) - 1)
        if tot + gaps > y1 - y0:
            k = (y1 - y0 - gaps) / tot
            for f in fit:
                f[1], f[4] = max(34, int(f[1] * k)), f[4] * k
            tot = sum(f[4] for f in fit)
        y = y0 if y0 < 600 else y1 - tot - gaps
        for j, (text, sz, font, ex, hh) in enumerate(fit):
            t = a + (.3 if a else 0) + .18 * j                      # after the transition has shown the new picture
            d = dict(text=text, x=x, y=round(y + hh / 2), valign="mid", align="left" if left else "center", size=sz, font=fonts[font], t0=round(t, 3), t1=round(z, 3), anim=rec["anim"], maxw=mw, color="light")
            d.update(ex)
            if d.get("deco") and d["anim"] in ("letters", "words", "write", "track"):
                d["anim"] = "fade_up"
            if card:
                d["out"] = False
            tx.append(d)
            y += hh + gap

    big = dict(beatdrop=124, colourpop=112, magazine=112, scrapbook=124, temple=104, cinema=100)[name]
    small = dict(beatdrop=58, colourpop=56, magazine=52, scrapbook=66, temple=54, cinema=52)[name]
    tr = dict(magazine=.01, temple=.03, cinema=.02).get(name, 0)

    # --- when: hook on the first picture, then name, then price, details in the gaps
    cut = [s["t0"] for s in S[1:]]                                  # last one is the end card
    hook_end = next((t for t in cut if t >= max(1.8, len(b.get("hook") or "") / 16)), end) if b.get("hook") else 0
    if hook_end >= end:
        hook_end = cut[0]
    has_price = bool(str(b.get("price", "")).strip())
    before = [s["t0"] for s in S[:-1] if s["t0"] >= hook_end - .01] or [0.]   # shots free for name and price
    price_a = before[-1] if rec["arc"] == "price_tease" else min(before, key=lambda t: abs(t - max(hook_end + 5, end * .62)))
    if len(before) > 1 and price_a == before[0]:
        price_a = before[1]
    price_z = next((t for t in cut if t >= price_a + 2.4), end)
    name_a = snap(lift) if lift and hook_end <= snap(lift) < price_a else before[0]
    name_z = next((t for t in cut if t > name_a), end)
    together = has_price and name_a == price_a                      # only one shot left for both

    nm = [(b["name"], big, "display", dict(track=tr))] if b.get("name") else []
    if nm and (b.get("name_ta") or b.get("fabric")):
        nm.append((b.get("name_ta") or b["fabric"], int(small * 1.15), "body", dict(lines=1, anim="fade_up")))
    pr = []
    if has_price:
        kind = rec["price"]
        ex = dict(lines=1, anim=dict(ticket="pop", tag="pop", box="rise", chip="fade_up", line="rise")[kind])
        if kind != "line":
            ex.update(deco=kind, fill="accent", color="on_accent", shadow=False)
        if b.get("mrp"):
            pr.append((money(b["mrp"]), int(small * 1.3), "body", dict(lines=1, strike=True, anim="fade_up")))
        pr.append((money(b["price"]), dict(ticket=100, tag=100, box=108, chip=92, line=128)[kind], "display", ex))
        if b.get("offer"):
            pr.append((b["offer"], small, "body", dict(lines=1, anim="fade_up")))

    if b.get("hook") and hook_end:
        put([(b["hook"], int(big * .9), "display", dict(track=tr))], 0, hook_end)
        tx[-1]["t0"] = 0.
    if together:
        put(nm + pr, name_a, price_z)
    else:
        if nm:
            put(nm, name_a, name_z)
        if pr:
            put(pr, price_a, price_z)
    plan["cover_time"] = round(min(name_a + 1.6, (name_a + name_z) / 2 + .3), 2)

    det = [d for d in b.get("details", []) if d]
    for s in S[:-1]:
        t = s["t0"]
        if t < hook_end - .01 or name_a - .01 <= t < name_z - .01 or has_price and price_a - .01 <= t < price_z - .01:
            continue
        w = s.get("label") or (det.pop(0) if det else None)
        if s.get("label") in det:
            det.remove(s["label"])
        if w and w not in [q["text"] for q in tx]:
            put([(w, int(small * 1.15), "body", {})], t, s["t1"])

    # --- end: the full saree stays on screen, with only facts the shop gave
    both = has_price and b.get("shop") and b.get("name")
    rows = [(b.get("shop") or b.get("name"), int(big * .74), "display", {}),
            (f"{b['name']}  {money(b['price'])}" if both else money(b["price"]) if has_price else None, int(small * 1.12), "body", {}),
            (b.get("cta"), int(small * .92), "body", dict(deco="chip", fill="accent", color="on_accent", shadow=False)),
            (b.get("contact"), int(small * .92), "body", dict(lines=1))]
    put([(t, z, f, dict(e, anim="fade_up")) for t, z, f, e in rows if t], end, plan["duration"], (1010, 1390), True)
    return tx


# ---------------------------------------------------------------- checks for plans edited by hand
def validate(p):
    e, ids = [], {m["id"]: m for m in p["media"]}
    S = p["shots"]
    if not S or abs(S[0]["t0"]) > 1e-3:
        e.append("the first shot must start at 0")
    for i, s in enumerate(S):
        w = f"shot {i}"
        if s["t1"] - s["t0"] < 1.5:
            e.append(f"{w}: only {s['t1'] - s['t0']:.2f} s. Every saree must be shown for 1.5 s or more")
        if set(s) & {"layout", "speed", "jumps", "punch", "shake"}:
            e.append(f"{w}: layouts, speed ramps, jumps and shakes are not supported; every shot is full screen and calm")
        if i and abs(s["t0"] - S[i - 1]["t1"]) > .001:
            e.append(f"{w}: starts at {s['t0']} but shot {i - 1} ends at {S[i - 1]['t1']}")
        if s.get("trans", "cut") not in E.TRANS:
            e.append(f"{w}: unknown transition '{s['trans']}'. Use {', '.join(E.TRANS)}")
        if s["media"] not in ids:
            e.append(f"{w}: unknown media '{s['media']}'")
        elif ids[s["media"]]["kind"] == "video" and "src_in" not in s:
            e.append(f"{w}: a video shot needs src_in, src_len, src_fps")
        elif ids[s["media"]]["kind"] == "video" and s["src_len"] > (s["t1"] - s["t0"]) * 1.02:
            e.append(f"{w}: the clip would run faster than real life; src_len must not exceed the shot length")
    if S and abs(S[-1]["t1"] - p["duration"]) > .002:
        e.append("the last shot must end at 'duration'")
    for i, t in enumerate(p["texts"]):
        for f in t["font"]:
            if f not in E.T.F:
                e.append(f"text {i}: unknown font '{f}'. Use {', '.join(E.T.F)}")
        if t["t1"] > p["duration"] + .01 or t["t0"] >= t["t1"]:
            e.append(f"text {i}: bad times")
    if e:
        raise SystemExit("ERROR in plan.json:\n  - " + "\n  - ".join(e))
