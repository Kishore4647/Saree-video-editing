"""Look at every photo and clip: size, sharpness, faces, colours, best moments, contact sheet."""
import hashlib, json, re
from pathlib import Path
import cv2
import numpy as np
from .common import FONTS, SKILL, imread, imwrite, run, tool

IMG = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".avif", ".bmp", ".tif", ".tiff"}
VID = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".3gp"}
AUD = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma"}


def load_photo(path, dst, longest=3200):
    """EXIF rotation, colour profile to sRGB (iPhone photos are Display-P3), then a working JPEG."""
    from PIL import Image, ImageCms, ImageOps
    import io
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    im = ImageOps.exif_transpose(Image.open(path))
    icc = im.info.get("icc_profile")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (245, 240, 232, 255))
        im = Image.alpha_composite(bg, im).convert("RGB")
    elif icc and im.mode == "RGB":
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    im = im.convert("RGB")
    im.thumbnail((longest, longest), Image.LANCZOS)
    a = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
    imwrite(dst, a, 95)
    return a


def probe(path):
    r = run([tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,avg_frame_rate,color_transfer,codec_name:stream_side_data=rotation:format=duration", "-of", "json", path])
    j = json.loads(r.stdout)
    if not j.get("streams"):
        raise ValueError("no video stream")
    s = j["streams"][0]
    a, b = (s.get("avg_frame_rate") or "30/1").split("/")
    fps = float(a) / float(b) if float(b) else 30
    rot = next((abs(int(d.get("rotation", 0))) for d in s.get("side_data_list", []) if "rotation" in d), 0)
    w, h = s["width"], s["height"]
    if rot in (90, 270):
        w, h = h, w
    return dict(w=w, h=h, fps=round(fps, 2), duration=round(float(j["format"]["duration"]), 2), hdr=s.get("color_transfer") in ("arib-std-b67", "smpte2084"))


def vf_colour(info):
    # phone HDR (iPhone HLG) to normal colour. This curve keeps fabric colours: measured dE 1.5, hable gave 19.7
    c = "crop={2}:{3}:{0}:{1},".format(*info["crop"]) if info.get("crop") else ""
    return c + ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:param=0.7:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p," if info["hdr"] else "")


def bars(img):
    """Black bars baked into a picture (screenshots, clips saved from other apps) -> [x, y, w, h] of the real picture, or None."""
    h, w = img.shape[:2]
    v = img.max(2)
    r, c = np.percentile(v, 98, axis=1) > 26, None
    if r.mean() < .25:
        return None
    y0, y1 = int(np.argmax(r)), h - int(np.argmax(r[::-1]))
    c = np.percentile(v[y0:y1], 98, axis=0) > 26
    if c.mean() < .25:
        return None
    x0, x1 = int(np.argmax(c)), w - int(np.argmax(c[::-1]))
    x0, x1 = (0 if x0 < w * .015 else x0 + 2), (w if w - x1 < w * .015 else x1 - 2)
    y0, y1 = (0 if y0 < h * .015 else y0 + 2), (h if h - y1 < h * .015 else y1 - 2)
    return None if (x0, y0, x1, y1) == (0, 0, w, h) else [x0, y0, x1 - x0, y1 - y0]


def faces(img):
    h, w = img.shape[:2]
    s = 640 / max(h, w)
    im = cv2.resize(img, (max(32, int(w * s)), max(32, int(h * s))), interpolation=cv2.INTER_AREA)
    det = _net()
    det.setInputSize((im.shape[1], im.shape[0]))
    _, r = det.detect(im)
    if r is None:
        return []
    out = [[round(float(v), 3) for v in (max(0, f[0] / im.shape[1]), max(0, f[1] / im.shape[0]), f[2] / im.shape[1], f[3] / im.shape[0])] for f in r]
    return sorted(out, key=lambda b: -b[2] * b[3])[:4]


def _net():
    if not hasattr(_net, "n"):
        # read through numpy: the C++ loader cannot open non-ASCII paths on Windows
        buf = np.fromfile(str(SKILL / "assets" / "models" / "yunet.onnx"), np.uint8)
        _net.n = cv2.FaceDetectorYN.create("onnx", buf, np.empty(0, np.uint8), (320, 320), 0.75)
    return _net.n


def sharp(g):
    return float(cv2.Laplacian(g, cv2.CV_32F).var())


def palette(img, fc=()):
    """Main fabric colours from the lower-centre of the picture, skin and grey excluded where possible."""
    h, w = img.shape[:2]
    im = cv2.resize(img[int(h * .25): int(h * .95), int(w * .2): int(w * .8)], (90, 120), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    px = im.reshape(-1, 3).astype(np.float32)
    skin = (hsv[:, 0] < 20) & (hsv[:, 1] > 40) & (hsv[:, 1] < 150) & (hsv[:, 2] > 90)
    keep = (hsv[:, 1] > 70) & (hsv[:, 2] > 45) & ~skin
    p = px[keep] if keep.mean() > .12 else px
    lab = cv2.cvtColor(p[None].astype(np.uint8), cv2.COLOR_BGR2LAB)[0].astype(np.float32)
    cv2.setRNGSeed(7)
    _, l, c = cv2.kmeans(lab, min(4, len(lab)), None, (3, 30, 1.), 3, cv2.KMEANS_PP_CENTERS)
    n = np.bincount(l.ravel(), minlength=len(c))
    rgb = cv2.cvtColor(c[None].astype(np.uint8), cv2.COLOR_LAB2RGB)[0]
    return ["#%02x%02x%02x" % tuple(int(v) for v in rgb[i]) for i in np.argsort(-n)]


def details(img, fc):
    """Two busy, sharp fabric areas away from the face: close-up candidates."""
    h, w = img.shape[:2]
    s = 480 / max(h, w)
    g = cv2.cvtColor(cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV).astype(np.float32)
    v, sat = g[..., 2], g[..., 1]
    e = cv2.GaussianBlur(np.abs(cv2.Laplacian(v, cv2.CV_32F)), (0, 0), 14) * (40 + cv2.GaussianBlur(sat, (0, 0), 14))
    H, Wd = e.shape
    bw = int(min(Wd * .46, H * .46 * 9 / 16)); bh = int(bw * 16 / 9)
    if bh >= H:
        return []
    m = cv2.boxFilter(e, -1, (bw, bh))
    yy, xx = np.mgrid[0:H, 0:Wd]
    m = m * (1 - .45 * np.abs(xx / Wd - .5) * 2)
    for f in fc:
        x, y, a, b = f
        m[(xx > (x - a * .6) * Wd - bw / 2) & (xx < (x + a * 1.6) * Wd + bw / 2) & (yy < (y + b * 1.5) * H + bh / 2) & (yy > (y - b) * H - bh / 2)] = 0
    if fc:                                              # stay on the person wearing it, not on the background
        x, y, a, b = fc[0]
        cx, cy = (x + a / 2) * Wd, (y + b) * H
        half = max(a * Wd * 1.5, bw * .35)
        m *= np.exp(-.5 * ((xx - cx) / half) ** 2) * (np.abs(xx - cx) < half * 1.25)
        m[yy < cy] = 0
        m *= np.clip(1.25 - (yy - cy) / (b * H * 7), .1, 1)
    m[: bh // 2] = m[H - bh // 2:] = 0
    m[:, : bw // 2] = m[:, Wd - bw // 2:] = 0
    out = []
    for _ in range(2):
        y, x = np.unravel_index(np.argmax(m), m.shape)
        if m[y, x] <= 0:
            break
        out.append([round(float(v), 3) for v in ((x - bw / 2) / Wd, (y - bh / 2) / H, bw / Wd, bh / H)])
        m[max(0, y - int(bh * .7)): y + int(bh * .7), max(0, x - int(bw * .7)): x + int(bw * .7)] = 0
    return out


def scan_video(path, info, tmp):
    """Sample 4 fps: steady + sharp + moving stretches score best; also finds hard cuts."""
    sw = 360 if info["w"] <= info["h"] else 640
    sh = int(sw * info["h"] / info["w"] / 2) * 2
    r = run([tool("ffmpeg"), "-v", "error", "-i", path, "-an", "-vf", f"{vf_colour(info)}fps=4,scale={sw}:{sh}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"])
    fr = np.frombuffer(r.stdout, np.uint8).reshape(-1, sh, sw, 3)
    g = [cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (90, 160)) for f in fr]
    sh_ = np.array([sharp(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)) for f in fr])
    br = np.array([x.mean() for x in g])
    mv = np.array([0.] + [float(np.abs(a.astype(int) - b).mean()) for a, b in zip(g, g[1:])])
    cuts = [round(i / 4, 2) for i in range(1, len(g)) if mv[i] > 32 and mv[i] > 3 * np.median(mv[max(1, i - 6): i + 7])]
    dark = br < .55 * np.median(br)                     # fades to black inside an edited clip: fence them off like cuts
    for i in np.where(dark)[0]:
        cuts += [max(0., (i - 1) / 4), min(info["duration"], (i + 1) / 4)]
    cuts = sorted({round(float(c), 2) for c in cuts if 0 < c < info["duration"]})
    q = sh_ / (np.median(sh_) + 1e-6) - 2. * dark
    q = np.clip(q, -2, 1.6) + np.clip(mv / 8, 0, 1) * .6 - (mv > 22) * .8 - ((br < 35) | (br > 225)) * 1.
    best, used = [], np.zeros(len(q), bool)
    for n in (10, 6, 4):                                # 2.5 s stretches first, then what is left between cuts
        while len(best) < min(8, max(2, int(info["duration"] / 2))):
            c = [(q[i:i + n].mean(), i) for i in range(0, len(q) - n + 1) if not used[i:i + n].any() and not any(i / 4 < k + .01 and k - .01 < (i + n) / 4 for k in cuts)]
            if not c or max(c)[0] < .55:
                break
            s, i = max(c)
            used[i:i + n] = True
            best.append([round(i / 4, 2), round(min(info["duration"], (i + n) / 4), 2), round(float(s), 2)])
    mid = fr[int(((best[0][0] + best[0][1]) / 2 if best else info["duration"] / 2) * 4) % len(fr)]
    ks = [int(k) for k in np.linspace(0, len(fr) - 1, 6)[1:5]]
    return best, cuts, mid, [(k / 4, fr[k]) for k in ks], float(np.median(sh_))


def analyze(folder, work):
    folder, work = Path(folder), Path(work)
    if not folder.is_dir():
        raise SystemExit(f"ERROR: media folder not found: {folder}")
    (work / "media").mkdir(parents=True, exist_ok=True)
    nat = lambda p: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]
    files = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in IMG | VID), key=nat)
    if not files:
        raise SystemExit(f"ERROR: no photos or videos in {folder}")
    out, tiles, bad, seen = [], [], [], {}
    for k, f in enumerate(files, 1):
        i = f"m{k:02d}"
        try:
            dig = hashlib.sha1(f.read_bytes()).hexdigest() if f.stat().st_size < 3e8 else str(f)
            if dig in seen:
                bad.append(dict(file=f.name, reason=f"exact copy of {seen[dig]}"))
                continue
            seen[dig] = f.name
            if f.suffix.lower() in IMG:
                dst = work / "media" / f"{i}.jpg"
                a = load_photo(f, dst)
                bb = bars(a)
                if bb:
                    a = a[bb[1]:bb[1] + bb[3], bb[0]:bb[0] + bb[2]].copy()
                    imwrite(dst, a, 95)
                h, w = a.shape[:2]
                fc = faces(a)
                m = dict(id=i, file=f.name, kind="photo", path=str(dst.resolve()), w=w, h=h, faces=fc, details=details(a, fc), palette=palette(a, fc))
                fr = [(None, a)]
                g = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
                m["sharpness"] = round(sharp(cv2.resize(g, None, fx=900 / max(h, w), fy=900 / max(h, w), interpolation=cv2.INTER_AREA)))
            else:
                info = probe(f)
                best, cuts, mid, fr, sh_ = scan_video(f, info, work)
                bb = bars(np.max([x for _, x in fr], 0))
                if bb:                                  # remove the bars and look again
                    k = info["w"] / mid.shape[1]
                    x, y, w, h = (int(q * k) // 2 * 2 for q in bb)
                    info.update(crop=[x, y, w, h], w=w, h=h)
                    best, cuts, mid, fr, sh_ = scan_video(f, info, work)
                fc = faces(mid)
                m = dict(id=i, file=f.name, kind="video", path=str(f.resolve()), **info, faces=fc, best=best, cuts=cuts, palette=palette(mid, fc), sharpness=round(sh_))
                g = cv2.cvtColor(mid, cv2.COLOR_BGR2GRAY)
            m["brightness"] = round(float(g.mean()))
            warn = ["black bars trimmed"] if bb else []
            if min(m["w"], m["h"]) < 700:
                warn.append("low resolution")
            if m["brightness"] < 60:
                warn.append("dark")
            if m["sharpness"] < 60:
                warn.append("soft/blurry")
            if m["w"] / m["h"] > 1.05:
                warn.append("landscape: only a tall slice fits the screen, the camera pans across it")
            m["warnings"] = warn
            out.append(m)
            tiles += [(m, t, x) for t, x in fr]
        except Exception as e:
            bad.append(dict(file=f.name, reason=str(e)[-200:]))
    if not out:
        raise SystemExit("ERROR: none of the files could be read: " + json.dumps(bad))
    sheet(tiles, work / "contact_sheet.jpg")
    return out, bad


def sheet(tiles, dst):
    """Numbered tiles with a 0-1 ruler, so an agent can read off focus points and boxes."""
    cw, ch, lab = 300, 400, 34
    cols = min(6, len(tiles))
    pages = [tiles[i:i + 24] for i in range(0, len(tiles), 24)]
    for n, pg in enumerate(pages):
        rows = -(-len(pg) // cols)
        S = np.full((rows * (ch + lab), cols * cw, 3), 28, np.uint8)
        for j, (m, t, im) in enumerate(pg):
            s = min((cw - 8) / im.shape[1], (ch - 8) / im.shape[0])
            q = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            h, w = q.shape[:2]
            for n_, (bx, by, bw, bh) in enumerate(m.get("details", []) if t is None else []):   # automatic close-ups, to be judged by eye
                cv2.rectangle(q, (int(bx * w), int(by * h)), (int((bx + bw) * w), int((by + bh) * h)), (0, 255, 0) if n_ == 0 else (255, 200, 0), 1)
            for d in range(1, 10):
                L = 12 if d == 5 else 6
                cv2.line(q, (w * d // 10, 0), (w * d // 10, L), (0, 255, 255), 1)
                cv2.line(q, (0, h * d // 10), (L, h * d // 10), (0, 255, 255), 1)
            y, x = (j // cols) * (ch + lab), (j % cols) * cw
            S[y + lab: y + lab + h, x + (cw - w) // 2: x + (cw - w) // 2 + w] = q
            cv2.putText(S, m["id"] + (f"  {t:.1f}s" if t is not None else f"  {m['w']}x{m['h']}"), (x + 8, y + 24), cv2.FONT_HERSHEY_SIMPLEX, .62, (255, 255, 255), 1, cv2.LINE_AA)
        imwrite(dst if n == 0 else dst.with_name(f"contact_sheet_{n + 1}.jpg"), S, 88)
