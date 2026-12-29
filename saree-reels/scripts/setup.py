#!/usr/bin/env python3
"""One-time setup: private Python runtime + listening models. Uses only the standard library.

  python setup.py [--home FOLDER] [--no-lyrics]

--home       where the runtime goes (about 2.5 GB with the lyrics model). Default: ~/.saree-reels
--no-lyrics  skip the 1.6 GB lyrics model; vocal/instrumental detection still works
Safe to run again: finished parts are skipped.
"""
import argparse, json, os, shutil, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
HF = "https://huggingface.co/"
AST, WH = HF + "Xenova/ast-finetuned-audioset-10-10-0.4593/resolve/main/", HF + "deepdml/faster-whisper-large-v3-turbo-ct2/resolve/main/"


def fetch(job):
    url, dst, least = job
    if dst.exists() and dst.stat().st_size >= least:
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(dst.name + ".part")
    for n in range(5):                                  # resume after a dropped connection
        have = part.stat().st_size if part.exists() else 0
        try:
            rq = urllib.request.Request(url, headers={"User-Agent": "saree-reels-setup", **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(rq, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            if part.stat().st_size >= least:
                os.replace(part, dst)
                print("  got", dst.name, flush=True)
                return
        except Exception as e:
            err = e
            if getattr(e, "code", 0) == 416:
                part.unlink()
    raise SystemExit(f"ERROR: could not download {url}. Check the internet connection and run setup again.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home"); ap.add_argument("--no-lyrics", action="store_true")
    a = ap.parse_args()
    rj = SKILL / "runtime.json"
    old = json.loads(rj.read_text(encoding="utf-8"))["home"] if rj.exists() else None
    home = Path(a.home or os.environ.get("SAREE_REELS_HOME") or old or Path.home() / ".saree-reels").expanduser().resolve()
    home.mkdir(parents=True, exist_ok=True)
    for t in ("ffmpeg", "ffprobe"):
        if not shutil.which(t):
            sys.exit(f"ERROR: {t} is missing. Windows: winget install Gyan.FFmpeg   Mac: brew install ffmpeg   Linux: apt install ffmpeg. Then open a new terminal and run setup again.")
    py = home / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    req = SKILL / "scripts" / "requirements.txt"
    uv = shutil.which("uv")
    if not py.exists():
        print("creating runtime in", home, flush=True)
        if uv:
            subprocess.check_call([uv, "venv", "--python", "3.12", str(home / "venv")])
        elif sys.version_info >= (3, 10):
            subprocess.check_call([sys.executable, "-m", "venv", str(home / "venv")])
        else:
            sys.exit("ERROR: Python 3.10 or newer is needed.")
    subprocess.check_call([uv, "pip", "install", "-q", "--python", str(py), "-r", str(req)] if uv else [str(py), "-m", "pip", "install", "-q", "-r", str(req)])
    m = home / "models"
    jobs = [(AST + "onnx/model_q4.onnx", m / "ast/model.onnx", 59_000_000), (AST + "config.json", m / "ast/config.json", 20_000)]
    if not a.no_lyrics:
        jobs += [(WH + f, m / "whisper-turbo" / f, n) for f, n in (("config.json", 500), ("preprocessor_config.json", 100), ("tokenizer.json", 1_000_000), ("vocabulary.json", 500_000), ("model.bin", 1_500_000_000))]
    print("downloading models (first time only)", flush=True)
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(fetch, jobs))
    rj.write_text(json.dumps({"home": home.as_posix()}), encoding="utf-8")
    sys.exit(subprocess.call([str(py), str(SKILL / "scripts" / "reel.py"), "doctor"]))


if __name__ == "__main__":
    main()
