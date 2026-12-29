#!/usr/bin/env python3
"""saree-reels command line. Works from any Python; it switches to its own runtime by itself.

  reel.py doctor
  reel.py analyze  --media FOLDER --song FILE --work DIR [--no-lyrics]
  reel.py templates --work DIR
  reel.py plan     --work DIR [--template NAME] [--seed N] [--duration S] [--song-start S]
  reel.py preview  --work DIR [--times 1.2,3.4]
  reel.py render   --work DIR --out FILE.mp4 [--draft]
  reel.py history
  reel.py shop     [--set shop="Name" --set contact="WhatsApp 9xxxxxxxxx" --set cta="DM to order"]
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srlib.common import SKILL, home, load, save, utf8_console  # noqa: E402


SHOP = ("shop", "contact", "cta")


def venv_python():
    v = home() / "venv"
    return v / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    utf8_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices="doctor analyze templates plan preview render qa history shop".split())
    ap.add_argument("--media"); ap.add_argument("--song"); ap.add_argument("--work"); ap.add_argument("--out")
    ap.add_argument("--template"); ap.add_argument("--seed", type=int); ap.add_argument("--duration", type=float); ap.add_argument("--song-start", type=float)
    ap.add_argument("--no-lyrics", action="store_true"); ap.add_argument("--draft", action="store_true"); ap.add_argument("--times"); ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()
    py = venv_python()
    if not py.exists():
        sys.exit(f"ERROR: not set up yet. Run:  python \"{SKILL / 'scripts' / 'setup.py'}\"")
    if Path(sys.prefix).resolve() != (home() / "venv").resolve():
        sys.exit(subprocess.call([str(py), str(Path(__file__).resolve()), *sys.argv[1:]]))
    if a.cmd == "doctor":
        return doctor()
    if a.cmd == "shop":
        p = load(home() / "shop.json", {})
        for kv in a.set:
            k, _, v = kv.partition("=")
            if k not in SHOP or not _:
                sys.exit(f"ERROR: use --set key=value with one of: {', '.join(SHOP)}")
            p[k] = v
        if a.set:
            save(home() / "shop.json", p)
        return print(json.dumps(p, ensure_ascii=False, indent=1))
    if a.cmd == "history":
        from srlib.director import history
        for h in history()[-15:]:
            print(f"{h['date']}  {h['template']:<10} {h['arc']:<13} {h.get('name', '')}  | song: {h.get('song', '')} | hook: {h.get('hook', '')}")
        return
    if not a.work:
        sys.exit("ERROR: --work DIR is required")
    w = Path(a.work)
    {"analyze": analyze, "templates": templates, "plan": plan, "preview": preview, "render": render, "qa": qa}[a.cmd](a, w)


def doctor():
    import shutil
    ok = True
    for t in ("ffmpeg", "ffprobe"):
        p = shutil.which(t); ok &= bool(p)
        print(f"[{'ok' if p else 'MISSING'}] {t}")
    for m in ("numpy", "cv2", "PIL", "pillow_heif", "uharfbuzz", "freetype", "onnxruntime", "faster_whisper"):
        try:
            __import__(m); print(f"[ok] {m}")
        except Exception as e:
            ok = False; print(f"[MISSING] {m}: {e}")
    for m, why in (("ast/model.onnx", "vocal/instrumental and instrument detection"), ("whisper-turbo/model.bin", "Tamil lyrics")):
        print(f"[{'ok' if (home() / 'models' / m).exists() else 'not installed'}] {why}")
    print("runtime:", home())
    sys.exit(0 if ok else 1)


def analyze(a, w):
    if not a.media:
        sys.exit("ERROR: --media FOLDER is required")
    from concurrent.futures import ThreadPoolExecutor
    from srlib import audio, media
    w.mkdir(parents=True, exist_ok=True)
    song = a.song
    if not song:                                       # a single song lying in the folder is used
        au = [p for p in Path(a.media).iterdir() if p.suffix.lower() in media.AUD]
        song = str(au[0]) if len(au) == 1 else None
    if song and not Path(song).is_file():
        sys.exit(f"ERROR: song file not found: {song}")
    with ThreadPoolExecutor(2) as ex:                  # picture and sound do not depend on each other
        fm = ex.submit(media.analyze, a.media, w)
        fs = ex.submit(audio.analyze, song, a.duration or 18, not a.no_lyrics) if song else None
        m, bad = fm.result()
        s = fs.result() if fs else None
    save(w / "media.json", m)
    if s:
        save(w / "song.json", s)
    print(f"MEDIA ({len(m)}) - look at {w / 'contact_sheet.jpg'}")
    for x in m:
        print(f"  {x['id']} {x['file']}  {x['kind']} {x['w']}x{x['h']}" + (f" {x['duration']}s best={[b[:2] for b in x['best'][:4]]}" if x["kind"] == "video" else "") + f" faces={len(x['faces'])} colours={x['palette'][:3]}" + (f"  ! {', '.join(x['warnings'])}" if x["warnings"] else ""))
    for b in bad:
        print(f"  SKIPPED {b['file']}: {b['reason']}")
    if s:
        print(f"SONG {s['duration']}s  type={s['type']} (voice {s.get('voice_score')})  feel={s['feel']} drive={s['drive']}  bpm={s['bpm']} beat_confidence={s['beat_confidence']} beats/bar={s['beats_per_bar']}")
        print("  sounds like:", s.get("tags"))
        print("  hints:", s.get("hints"))
        print("  best windows:", s["windows"])
        if s.get("lyrics"):
            print(f"  lyrics language={s['lyrics']['language']} (machine transcription, may contain mistakes):")
            for l in s["lyrics"]["lines"]:
                print(f"    {l['t0']:.1f}-{l['t1']:.1f} [{l['conf']}] {l['text']}")
    else:
        print("SONG none given")


def templates(a, w):
    from srlib import director
    s, b = load(w / "song.json", {"feel": "medium", "type": ""}), load(w / "brief.json", {})
    for r in director.rank(s, b, director.history()):
        print(f"{r['template']:<10} {r['score']:>7} {'BLOCKED ' if r['blocked'] else ''}{director.TEMPLATES[r['template']]['about']}  [{r['why']}]")


def show(p):
    print(f"template={p['template']} seed={p['seed']} arc={p['recipe']['arc']} duration={p['duration']:.2f}s song_start={(p.get('song') or {}).get('start')}")
    for i, s in enumerate(p["shots"]):
        print(f"  {i:>2} {s['t0']:6.2f}-{s['t1']:6.2f} {s.get('trans', 'start'):<10}{s['media']} {'close-up' if s.get('region') else 'whole   '} {s['motion']:<9} {s.get('label', '')}")
    for t in p["texts"]:
        print(f"  text {t['t0']:6.2f}-{t['t1']:6.2f} y={t['y']:<5}{t['anim']:<8} {t['text']}")


def plan(a, w):
    from srlib import director, qa as Q
    b = {**load(home() / "shop.json", {}), **{k: v for k, v in load(w / "brief.json").items() if v not in (None, "")}}
    m = load(w / "media.json")
    known = {x["file"] for x in m} | {x["id"] for x in m}
    for k in b.get("media", {}):
        if k not in known:
            sys.exit(f"ERROR: brief.json names media '{k}', which was not analysed. Known: {', '.join(sorted(known))}")
    p = director.make(load(w / "song.json", {}) or None, m, b, a.template, a.seed, a.duration, a.song_start)
    director.validate(p)
    save(w / "plan.json", p)
    show(p)
    report(*Q.check_plan(p))


def report(fail, warn):
    for x in fail:
        print("FAIL:", x)
    for x in warn:
        print("note:", x)
    if not fail:
        print("plan checks: ok" if not warn else "plan checks: ok, with notes")


def preview(a, w):
    from srlib import director, render as R
    p = load(w / "plan.json"); director.validate(p)
    if a.times:
        ts = [float(x) for x in a.times.split(",")]
    else:
        ts = sorted({round(s["t0"] + (s["t1"] - s["t0"]) * .62, 2) for s in p["shots"]} | {round(min(t["t0"] + .9, (t["t0"] + t["t1"]) / 2 + .2), 2) for t in p["texts"]})
        ts = [t for i, t in enumerate(ts) if i == 0 or t - ts[i - 1] > .2]
        step = max(1, -(-len(ts) // 30)); ts = ts[::step]
    R.stills(p, w, ts, w / "preview.jpg")
    print("look at", w / "preview.jpg")


def render(a, w):
    from srlib import director, qa as Q, render as R
    p = load(w / "plan.json"); director.validate(p)
    out = Path(a.out) if a.out else w / ("draft.mp4" if a.draft else "reel.mp4")
    p["out"] = str(out.resolve())
    f, n = Q.check_plan(p)
    if f and not a.draft:
        report(f, n); sys.exit("ERROR: fix the plan before the final render")
    R.render(p, w, out, a.draft)
    if a.draft:
        return
    f, n, i = Q.check_file(p, out, w)
    print("file:", i)
    report(f, n)
    if f:
        sys.exit(1)
    director.remember(p, out.resolve())
    R.stills(p, w, [round((k + .5) * p["duration"] / 18, 2) for k in range(18)], w / "final_sheet.jpg")
    print(f"DONE {out}\n     {out.with_name(out.stem + '_nosound.mp4').name}, {out.with_name(out.stem + '_cover.jpg').name}\nlook at {w / 'final_sheet.jpg'}")


def qa(a, w):
    from srlib import qa as Q
    p = load(w / "plan.json")
    report(*Q.check_plan(p))


if __name__ == "__main__":
    main()
