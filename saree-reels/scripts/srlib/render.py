"""Plan -> mp4. Clips are pre-cut to frames, chunks render in parallel, then sound is mixed and levelled."""
import json, os, re, shutil, subprocess, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from . import engine as E
from .common import FPS, H, W, imwrite, run, tool
from .media import vf_colour

VENC = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def prep(plan, work):
    """Cut each used clip range into JPEG frames (exact seeking, any codec, any phone)."""
    M = {m["id"]: m for m in plan["media"]}
    jobs = {}
    for s in plan["shots"]:
        m = M[s["media"]]
        if m["kind"] == "video":
            jobs[E.vkey(s)] = (s, m)

    def one(kv):
        k, (q, m) = kv
        d = Path(work) / "cache" / k
        if (d / "ok").exists():
            return
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        n = E.src_total(q) + .1
        short = min(m["w"], m["h"])
        sc = f"scale={'-2:1440' if m['w'] > m['h'] else '1440:-2'}:flags=lanczos," if short > 1500 else ""
        run([tool("ffmpeg"), "-v", "error", "-ss", q["src_in"], "-i", m["path"], "-t", round(n, 3), "-an", "-vf",
             f"{vf_colour(m)}fps={q['src_fps']},{sc}format=yuvj420p", "-threads", "2", "-q:v", "2", str(d / "%05d.jpg")])
        if not any(d.glob("*.jpg")):
            raise RuntimeError(f"no frames in {m['file']} at {q['src_in']}s")
        (d / "ok").touch()

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, jobs.items()))


def chunk(a):
    plan, work, n0, n1, out, scale, crf, preset = a
    ctx = E.Ctx(plan, work)
    w, h = (W, H) if scale == 1 else (int(W * scale) // 2 * 2, int(H * scale) // 2 * 2)
    p = subprocess.Popen([tool("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                          "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", *VENC, "-crf", str(crf), "-maxrate", "14M", "-bufsize", "20M", "-preset", preset, "-threads", "2", "-g", "60", str(out)], stdin=subprocess.PIPE)
    for n in range(n0, n1):
        f = E.frame(ctx, n)
        if scale != 1:
            f = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("video encoder failed")


def stills(plan, work, times, dst, cols=6, tw=270):
    """Contact sheet of chosen moments, rendered straight from the plan."""
    prep(plan, work)
    n = min(6, os.cpu_count() or 2, len(times))
    with ProcessPoolExecutor(n) as ex:
        parts = list(ex.map(_still, [(plan, str(work), times[i::n], tw) for i in range(n)]))
    got = {t: f for p in parts for t, f in p}
    th = int(tw * 16 / 9)
    S = np.full((-(-len(times) // cols) * (th + 26), cols * (tw + 6), 3), 24, np.uint8)
    for i, t in enumerate(times):
        y, x = i // cols * (th + 26), i % cols * (tw + 6)
        S[y + 24:y + 24 + th, x:x + tw] = got[t]
        cv2.putText(S, f"{t:.2f}s", (x + 4, y + 17), cv2.FONT_HERSHEY_SIMPLEX, .5, (255, 255, 255), 1, cv2.LINE_AA)
    imwrite(dst, S, 90)


def _still(a):
    plan, work, ts, tw = a
    c = E.Ctx(plan, work)
    return [(t, cv2.resize(E.frame(c, min(int(t * FPS), int(plan["duration"] * FPS) - 1)), (tw, int(tw * 16 / 9)), interpolation=cv2.INTER_AREA)) for t in ts]


def sound(plan, work, out):
    s, D = plan["song"], plan["duration"]
    cmd = [tool("ffmpeg"), "-hide_banner", "-y", "-ss", s["start"], "-t", D, "-i", s["file"]]
    ch = f"[0:a:0]aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.04,afade=t=out:st={max(0, D - .7):.3f}:d=0.7,apad,atrim=0:{D}[m]"
    ln = f"loudnorm=I={s.get('gain_lufs', -14)}:TP=-1.5:LRA=11"
    r = run([*cmd, "-filter_complex", ch + f";[m]{ln}:print_format=json[o]", "-map", "[o]", "-f", "null", "-"])
    j = json.loads(re.findall(r"\{[^{}]+\}", r.stderr.decode("utf-8", "replace"))[-1])
    if j["input_i"] in ("-inf", "inf"):
        raise SystemExit("ERROR: this part of the song is silent. Choose another song_start.")
    ln += "".join(f":measured_{a}={j['input_' + b]}" for a, b in (("I", "i"), ("TP", "tp"), ("LRA", "lra"), ("thresh", "thresh"))) + f":offset={j['target_offset']}:linear=true"
    run([*cmd, "-filter_complex", ch + f";[m]{ln},aresample=48000,alimiter=limit=0.84:level=false[o]", "-map", "[o]", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", out])


def render(plan, work, out, draft=False, log=print):
    work, out = Path(work), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    t = time.time()
    prep(plan, work)
    N = int(round(plan["duration"] * FPS))
    k = max(1, min(6, (os.cpu_count() or 2) // 2, N // 30))
    ed = [N * i // k for i in range(k + 1)]
    tmp = work / "chunks"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    args = [(plan, str(work), a, b, tmp / f"{i:02d}.mp4", .5 if draft else 1, 24 if draft else 17, "ultrafast" if draft else "medium") for i, (a, b) in enumerate(zip(ed, ed[1:]))]
    with ProcessPoolExecutor(k) as ex:
        list(ex.map(chunk, args))
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{i:02d}.mp4'\n" for i in range(k)), encoding="utf-8")
    cat = [tool("ffmpeg"), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst]
    if plan.get("song"):
        au = work / "sound.m4a"
        sound(plan, work, au)
        run([*cat, "-i", au, "-map", "0:v", "-map", "1:a", "-c", "copy", "-t", plan["duration"], "-movflags", "+faststart", out])
    else:
        run([*cat, "-c", "copy", "-movflags", "+faststart", out])
    if not draft:
        # same picture, no sound: for adding the song from the Instagram/YouTube library
        run([*cat, "-c", "copy", "-movflags", "+faststart", out.with_name(out.stem + "_nosound.mp4")])
        c = E.Ctx(plan, work)
        imwrite(out.with_name(out.stem + "_cover.jpg"), E.frame(c, int(plan.get("cover_time", 1.5) * FPS)), 94)
    shutil.rmtree(tmp, ignore_errors=True)
    log(f"rendered {plan['duration']:.1f}s in {time.time() - t:.0f}s -> {out}")
