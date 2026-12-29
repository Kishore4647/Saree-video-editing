"""Shared helpers: paths, runtime home, unicode-safe image IO, ffmpeg calls."""
import json, os, shutil, subprocess, sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
FONTS = SKILL / "assets" / "fonts"
W, H, FPS = 1080, 1920, 30

# Reels/Shorts UI covers the top bar, the caption block at the bottom and the
# button column on the lower right. Text stays inside this box.
SAFE = dict(x0=64, x1=1016, y0=270, y1=1400, right_lower=930, lower_from=1100)


def home():
    """Runtime folder (venv, models, history) shared by every agent."""
    if os.environ.get("SAREE_REELS_HOME"):
        return Path(os.environ["SAREE_REELS_HOME"])
    p = SKILL / "runtime.json"
    if p.exists():
        return Path(json.loads(p.read_text(encoding="utf-8"))["home"])
    return Path.home() / ".saree-reels"


def load(p, default=None):
    p = Path(p)
    if not p.exists():
        if default is not None:
            return default
        raise SystemExit(f"ERROR: file not found: {p}")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"ERROR: {p} is not valid JSON: {e}")


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def tool(name):
    t = shutil.which(name)
    if not t:
        raise SystemExit(f"ERROR: {name} not found on PATH. Install FFmpeg "
                         "(Windows: winget install Gyan.FFmpeg, Mac: brew install ffmpeg), reopen the terminal, retry.")
    return t


def run(args, **kw):
    r = subprocess.run([str(a) for a in args], capture_output=True, stdin=subprocess.DEVNULL, **kw)
    if r.returncode:
        raise RuntimeError(f"{Path(str(args[0])).name} failed:\n" + r.stderr.decode("utf-8", "replace")[-1500:])
    return r


def imread(path, flags=None):
    # cv2.imread cannot open non-ASCII paths (Tamil folder names) on Windows
    import cv2, numpy as np
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR if flags is None else flags)


def imwrite(path, img, q=92):
    import cv2
    ok, buf = cv2.imencode(Path(path).suffix, img, [cv2.IMWRITE_JPEG_QUALITY, q] if str(path).lower().endswith("jpg") else [])
    if not ok:
        raise RuntimeError(f"cannot encode {path}")
    buf.tofile(str(path))


def utf8_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
