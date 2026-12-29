"""Checks on the finished file and on the plan. Anything under 'fail' must be fixed before delivery."""
import json, re
from pathlib import Path
import cv2
import numpy as np
from . import director, engine as E
from .common import FPS, H, SAFE, W, run, tool


def text_boxes(plan):
    c = E.Ctx.__new__(E.Ctx)
    c.pal, c.fonts = plan["style"]["palette"], plan["style"]["fonts"]
    return [(d, E.Text(d, c.pal, c.fonts).box()) for d in plan["texts"]]


def check_plan(plan):
    fail, warn = [], []
    bx = text_boxes(plan)
    for d, (x0, y0, x1, y1) in bx:
        n = d["text"][:28]
        if x0 < SAFE["x0"] - 24 or x1 > SAFE["x1"] + 24 or y0 < SAFE["y0"] - 20 or y1 > SAFE["y1"] + 20:
            fail.append(f"text '{n}' leaves the safe area ({x0:.0f},{y0:.0f})-({x1:.0f},{y1:.0f})")
        vis = d["t1"] - d["t0"]
        if vis < max(.8, len(d["text"]) / 22):
            warn.append(f"text '{n}' is on screen only {vis:.1f}s")
    for i, (a, p) in enumerate(bx):
        for b, q in bx[i + 1:]:
            if min(a["t1"], b["t1"]) - max(a["t0"], b["t0"]) > .1 and min(p[2], q[2]) - max(p[0], q[0]) > 4 and min(p[3], q[3]) - max(p[1], q[1]) > 4:
                fail.append(f"texts overlap: '{a['text'][:20]}' and '{b['text'][:20]}'")
    pr = plan["brief"].get("price")
    if pr and not re.search(r"\d", director.money(pr)):
        fail.append(f"the price '{pr}' has no number in it")
    for k in ("price", "mrp"):                          # digits on screen must equal the digits the user gave
        g = re.sub(r"\D", "", re.sub(r"\.\d{1,2}(?!\d)", "", str(plan["brief"].get(k) or "")))
        if g and not any(g == re.sub(r"\D", "", re.sub(r"\.\d{1,2}(?!\d)", "", d["text"])) for d in plan["texts"]):
            fail.append(f"{k} on screen does not match the brief: {plan['brief'][k]}")
    if pr and not any(director.money(pr) in d["text"] for d in plan["texts"]):
        fail.append("the price is missing from the video")
    used = {s["media"] for s in plan["shots"]}
    left = [m["file"] for m in plan["media"] if m["id"] not in used and (plan["brief"].get("media", {}).get(m["file"]) or {}).get("role") != "skip"]
    if left:
        warn.append("not used: " + ", ".join(left))
    h = [x for x in director.history() if x["out"] != plan.get("out")]
    if h:
        ds = [(round(director.recipe_distance(plan["recipe"], x), 2), x.get("name") or x["out"]) for x in h[-10:]]
        m = min(ds)
        if m[0] < .35:
            warn.append(f"looks close to the earlier reel '{m[1]}' (difference {m[0]}); plan again with a new seed or template")
        if any(x.get("hook") and x["hook"] == plan["brief"].get("hook") for x in h):
            warn.append("this hook line was used before; write a new one")
    return fail, warn


def check_file(plan, out, work):
    fail, warn = [], []
    j = json.loads(run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", out]).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    if (v["width"], v["height"]) != (W, H):
        fail.append(f"size is {v['width']}x{v['height']}")
    if v["codec_name"] != "h264" or v["pix_fmt"] != "yuv420p":
        fail.append("not H.264 yuv420p")
    if abs(float(j["format"]["duration"]) - plan["duration"]) > .12:
        fail.append(f"length {j['format']['duration']} differs from plan {plan['duration']}")
    lufs = None
    if plan.get("song"):
        if not a:
            fail.append("no audio")
        else:
            e = run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", out, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr.decode("utf-8", "replace")
            lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1])
            pk = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)[-1])
            if lufs < -20 or lufs > -11:
                warn.append(f"loudness {lufs} LUFS")
            if pk > 0:
                fail.append(f"audio clips ({pk} dBTP)")
    r = run([tool("ffmpeg"), "-v", "error", "-i", out, "-vf", "scale=90:160", "-f", "rawvideo", "-pix_fmt", "gray", "-"]).stdout
    g = np.frombuffer(r, np.uint8).reshape(-1, 160, 90).astype(np.float32)
    if abs(len(g) - plan["duration"] * FPS) > 1:
        fail.append(f"{len(g)} frames, expected {plan['duration'] * FPS:.0f}")
    blk = np.where(g.std((1, 2)) < 3)[0]
    if len(blk):
        fail.append(f"{len(blk)} blank frames, first at {blk[0] / FPS:.2f}s")
    df = np.abs(np.diff(g, axis=0)).mean((1, 2))
    run_, worst = 0, (0, 0)
    for i, x in enumerate(df[: int(plan["shots"][-1]["t0"] * FPS)]):
        run_ = run_ + 1 if x < .02 else 0
        worst = max(worst, (run_, i))
    if worst[0] > 20:
        warn.append(f"picture stands still for {worst[0] / FPS:.1f}s near {worst[1] / FPS:.1f}s")
    # full screen and unfiltered: away from the words, each finished shot must equal the plain photo or clip, edge to edge
    ctx, bx, worst = E.Ctx(plan, work), text_boxes(plan), 0.
    cap = cv2.VideoCapture(str(out))
    for i, s in enumerate(plan["shots"]):
        n = int((s["t0"] + s["t1"]) / 2 * FPS)
        cap.set(cv2.CAP_PROP_POS_FRAMES, n)
        ok, a = cap.read()
        if not ok:
            fail.append(f"cannot read frame {n}")
            continue
        b, ok = E.picture(ctx, n / FPS), np.ones((H, W), bool)
        for d, (x0, y0, x1, y1) in bx:
            if d["t0"] <= n / FPS <= d["t1"]:
                ok[max(0, int(y0) - 60):int(y1) + 60, max(0, int(x0) - 60):int(x1) + 60] = False
        lab = [cv2.cvtColor(cv2.GaussianBlur(x, (0, 0), 6).astype(np.float32) / 255, cv2.COLOR_BGR2LAB) for x in (a, b)]
        e = float(np.percentile(np.linalg.norm(lab[0] - lab[1], axis=2)[ok], 95))
        worst = max(worst, e)
        if e > 5:
            fail.append(f"shot {i} does not match its source picture (colour difference {e:.1f})")
    cap.release()
    return fail, warn, dict(shortest_shot=round(min(s["t1"] - s["t0"] for s in plan["shots"]), 2), colour_error=round(worst, 1), lufs=lufs, frames=len(g), size_mb=round(int(j["format"]["size"]) / 1e6, 1))
