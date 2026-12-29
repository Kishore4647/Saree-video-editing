"""Song understanding: beats, bars, sections, vocal/instrumental, mood, lyrics, best window."""
import hashlib, json, re
from pathlib import Path
import numpy as np
from .common import home, run, save, tool

SR, HOP, NFFT = 22050, 512, 2048
FR = SR / HOP


def decode(path, sr=SR):
    r = run([tool("ffmpeg"), "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", sr, "-f", "f32le", "-"])
    y = np.frombuffer(r.stdout, np.float32)
    if len(y) < sr * 5:
        raise SystemExit("ERROR: the song has no audio or is shorter than 5 seconds.")
    return y


def stft_mag(y, n=NFFT, hop=HOP):
    y = np.pad(y, n // 2)
    win = np.hanning(n).astype(np.float32)
    N = 1 + (len(y) - n) // hop
    out = np.empty((N, n // 2 + 1), np.float32)
    for i in range(0, N, 2048):
        idx = np.arange(i, min(N, i + 2048))[:, None] * hop + np.arange(n)
        out[i:i + len(idx)] = np.abs(np.fft.rfft(y[idx] * win, axis=1))
    return out


def melbank(sr, n, bands, fmin=30, fmax=None):
    m = lambda f: 2595 * np.log10(1 + f / 700)
    inv = lambda x: 700 * (10 ** (x / 2595) - 1)
    e = inv(np.linspace(m(fmin), m(fmax or sr / 2), bands + 2))
    f = np.fft.rfftfreq(n, 1 / sr)
    return np.stack([np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None)
                     for a, b, c in zip(e, e[1:], e[2:])]).astype(np.float32)


def smooth(x, n):
    n = max(1, int(n))
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), "edge"), np.ones(n) / n, "valid")


def beat_track(on):
    """Tempo by autocorrelation with a log-normal prior, beats by dynamic programming."""
    x = on - on.mean()
    ac = np.fft.irfft(np.abs(np.fft.rfft(x, 2 * len(x))) ** 2)[: int(FR * 2.5)]
    ac = ac / (ac[0] + 1e-9)
    lags = np.arange(len(ac))
    bpm = 60 * FR / np.maximum(lags, 1)
    prior = np.exp(-0.5 * (np.log2(bpm / 105) / 0.75) ** 2)
    s = ac * prior
    s[: int(60 * FR / 200)] = -1
    L = int(np.argmax(s))
    a, b, c = ac[L - 1], ac[L], ac[min(L + 1, len(ac) - 1)]
    per = L + (0.5 * (a - c) / (a - 2 * b + c) if abs(a - 2 * b + c) > 1e-9 else 0)
    o = on / (on.std() + 1e-9)
    w = int(per / 8) or 1
    g = np.exp(-0.5 * (np.arange(-3 * w, 3 * w + 1) / w) ** 2)
    loc = np.convolve(o, g / g.sum(), "same")
    score, back = loc.copy(), np.full(len(o), -1)
    lo, hi = int(per * .55), int(per * 1.9)
    cand = np.arange(lo, hi + 1)
    pen = -120 * np.log(cand / per) ** 2
    for t in range(hi, len(o)):
        v = score[t - cand] + pen
        k = int(np.argmax(v))
        if v[k] > 0:
            score[t] += v[k]
            back[t] = t - cand[k]
    t = len(o) - hi + int(np.argmax(score[-hi:]))
    beats = []
    while t >= 0:
        beats.append(t)
        t = back[t]
    beats = np.array(beats[::-1])
    ioi = np.diff(beats)
    steady = float(np.clip(1 - np.std(ioi) / (np.mean(ioi) + 1e-9) * 3, 0, 1)) if len(ioi) > 3 else 0
    contrast = float(np.clip((o[beats].mean() - o.mean()) / 1.5, 0, 1)) if len(beats) else 0
    conf = round(0.4 * steady + 0.35 * float(np.clip(ac[L] * 2.2, 0, 1)) + 0.25 * contrast, 2)
    return beats, 60 * FR / per, conf


def meter(beats, low, on):
    """Beats per bar (3 or 4 family, which also covers 6 and 8) and downbeat phase."""
    f = lambda e: np.array([e[max(0, b - 2): b + 3].max() for b in beats])
    s = f(low) / (low.std() + 1e-9) + 0.5 * f(on) / (on.std() + 1e-9)
    s = s - smooth(s, 9)
    best = (4, 0, -9.)
    for m in (4, 3):
        for p in range(m):
            v = (s[p::m].mean() - np.delete(s, np.arange(p, len(s), m)).mean()) - (0.12 if m == 3 else 0)
            if v > best[2]:
                best = (m, p, float(v))
    return best


# ---- AudioSet tagging -------------------------------------------------------
SING = ["Singing", "Vocal music", "Song", "Male singing", "Female singing", "Child singing", "Choir", "Chant", "Mantra", "Rapping", "A capella"]
VOICE = ["Singing", "Male singing", "Female singing", "Child singing", "Chant", "Mantra", "Rapping", "Speech", "Vocal music", "Choir"]


def tag(y16, win_starts):
    import onnxruntime as ort
    d = home() / "models" / "ast"
    if not (d / "model.onnx").exists():
        return None
    lab = json.loads((d / "config.json").read_text())["id2label"]
    so = ort.SessionOptions()
    so.log_severity_level = 3
    ses = ort.InferenceSession(str(d / "model.onnx"), so, providers=["CPUExecutionProvider"])
    # Kaldi-style 128-bin filterbank, as the model was trained on
    mel = lambda f: 1127 * np.log(1 + f / 700)
    ed = np.linspace(mel(20), mel(8000), 130)
    fm = mel(np.fft.rfftfreq(512, 1 / 16000))
    fb = np.stack([np.clip(np.minimum((fm - a) / (b - a), (c - fm) / (c - b)), 0, None) for a, b, c in zip(ed, ed[1:], ed[2:])])
    out = []
    for s in win_starts:
        x = y16[int(s * 16000): int(s * 16000) + 160000]
        if len(x) < 16000:
            continue
        x = x - x.mean()
        N = 1 + (len(x) - 400) // 160
        fr = x[np.arange(N)[:, None] * 160 + np.arange(400)].astype(np.float64)
        fr -= fr.mean(1, keepdims=True)
        fr = np.concatenate([fr[:, :1] * 0.03, fr[:, 1:] - 0.97 * fr[:, :-1]], 1) * np.hanning(400)
        p = np.abs(np.fft.rfft(fr, 512)) ** 2
        f = np.log(np.maximum(p @ fb.T, 1.19e-7))
        f = np.pad(f, ((0, max(0, 1024 - N)), (0, 0)))[:1024]
        f = ((f + 4.2677393) / (4.5689974 * 2)).astype(np.float32)
        z = ses.run(None, {ses.get_inputs()[0].name: f[None]})[0][0]
        out.append((s, 1 / (1 + np.exp(-z))))
    return [lab[str(i)] for i in range(len(lab))], out


def transcribe(y16, windows):
    d = home() / "models" / "whisper-turbo"
    if not (d / "model.bin").exists():
        return None
    from faster_whisper import WhisperModel
    m = WhisperModel(str(d), device="cpu", compute_type="int8", cpu_threads=8)
    res, lang, indic = [], None, 0
    for a, b in windows:
        seg, info = m.transcribe(y16[int(a * 16000): int(b * 16000)], beam_size=1, language=lang,
                                 condition_on_previous_text=False, vad_filter=False, temperature=0.0)
        if lang is None and info.language_probability > 0.6:
            lang = info.language
        for s in seg:
            # Indic script is evidence of singing even when the words are too unsure to show
            indic += len(re.findall(r"[\u0900-\u0d7f]", s.text)) if s.avg_logprob > -1.5 and s.compression_ratio < 2.6 else 0
            # drop the text Whisper invents over music
            if s.no_speech_prob > 0.6 or s.avg_logprob < -1.1 or s.compression_ratio > 2.4:
                continue
            if re.sub(r"\W", "", s.text).lower() in ("", "thankyou", "thanksforwatching", "you", "music", "thankyouforwatching", "bye"):
                continue
            res.append(dict(t0=round(a + s.start, 2), t1=round(a + s.end, 2), text=s.text.strip(), conf=round(float(np.exp(s.avg_logprob)), 2)))
        yield_lang = (info.language, round(info.language_probability, 2))
    return dict(language=lang or yield_lang[0], language_prob=yield_lang[1], indic_chars=indic, lines=res)


def windows(dur, beats, dbeats, env, nov, target, n=3):
    """Rank candidate song windows: strong, lifts early, starts on a bar, ends on a bar."""
    cands = []
    starts = [d for d in dbeats if d + min(target, dur - .5) <= dur + 0.01] or [0.0]
    g = env / (np.percentile(env, 95) + 1e-9)
    for s in starts:
        a, b = int(s * FR), int(min(dur, s + target) * FR)
        seg = g[a:b]
        if len(seg) < 10:
            continue
        k = int(len(seg) * .12), int(len(seg) * .45)
        lift = nov[a + k[0]: a + k[1]]
        li = int(np.argmax(lift)) if len(lift) else 0
        sc = seg.mean() + 0.6 * (lift.max() if len(lift) else 0) + 0.25 * nov[max(0, a - 12): a + 12].max() - 0.8 * (seg < 0.12).mean()
        cands.append((float(sc), float(s), float(s + (k[0] + li) / FR)))
    cands.sort(reverse=True)
    out = []
    for sc, s, l in cands:
        if all(abs(s - o["start"]) > 8 for o in out):
            out.append(dict(start=round(s, 3), lift=round(l, 3), score=round(sc, 3)))
        if len(out) == n:
            break
    return out


def analyze(path, target=20.0, lyrics=True):
    """The same song is often used again, so results are kept by file content."""
    k = hashlib.sha1(Path(path).read_bytes() + f"v5|{target}|{lyrics}|{(home() / 'models/whisper-turbo/model.bin').exists()}".encode()).hexdigest()[:20]
    c = home() / "song_cache" / f"{k}.json"
    if c.exists():
        return dict(json.loads(c.read_text(encoding="utf-8")), file=str(Path(path).resolve()))
    r = _analyze(path, target, lyrics)
    save(c, r)
    return r


def _analyze(path, target, lyrics):
    y = decode(path)
    dur = len(y) / SR
    M = stft_mag(y)
    mb = np.log1p(200 * (M @ melbank(SR, NFFT, 64).T) / (M.max() + 1e-9) * 8)
    d = np.maximum(0, mb[2:] - mb[:-2])
    d = np.pad(d, ((2, 0), (0, 0)))
    on, low = d.mean(1), d[:, :8].mean(1)
    on = np.maximum(0, on - smooth(on, FR))
    low = np.maximum(0, low - smooth(low, FR))
    beats, bpm, conf = beat_track(on)
    # rms, smoothed to 1.5 s, gives sections and lifts
    rms = np.sqrt((M ** 2).mean(1))
    env = smooth(rms, FR * 1.5)
    n = int(FR * 2)
    e = np.log(env + env.max() * 1e-3)
    cs = np.concatenate([[0], np.cumsum(e)])
    i = np.arange(len(e))
    fwd = (cs[np.minimum(i + n, len(e))] - cs[i]) / np.maximum(1, np.minimum(i + n, len(e)) - i)
    bwd = (cs[i] - cs[np.maximum(0, i - n)]) / np.maximum(1, i - np.maximum(0, i - n))
    nov = np.maximum(0, fwd - bwd)
    nov[: 5] = 0
    nov /= max(nov.max(), 0.35)
    bt = beats / FR
    mt, ph, _ = meter(beats, low, on) if len(beats) > 12 else (4, 0, 0)
    down = bt[ph::mt]
    pk = [k for k in range(2, len(on) - 2) if on[k] == on[max(0, k - 5): k + 6].max() and on[k] > on.mean() + 1.2 * on.std()]
    bright = float((M @ np.fft.rfftfreq(NFFT, 1 / SR).astype(np.float32)).sum() / (M.sum() + 1e-9))
    dens = len(pk) / dur
    fq = np.fft.rfftfreq(NFFT, 1 / SR)
    perc = float(d.mean() / (mb.mean() + 1e-9))
    bass = float((M[:, fq < 150] ** 2).sum() / ((M ** 2).sum() + 1e-9))
    hi = float(M[:, fq > 4000].sum() / (M.sum() + 1e-9))
    y16 = decode(path, 16000)
    wins = windows(dur, bt, list(down), env, nov, target)

    r = dict(file=str(Path(path).resolve()), duration=round(dur, 2), bpm=round(bpm, 1), beat_confidence=conf, beats_per_bar=mt,
             beats=[round(float(b), 3) for b in bt], downbeats=[round(float(b), 3) for b in down],
             accents=[round(k / FR, 3) for k in pk], onset_density=round(dens, 2), brightness_hz=round(bright),
             energy_curve=[round(float(v), 2) for v in (env / env.max())[:: int(FR)]], windows=wins)

    st = [s for s in np.linspace(0, max(0, dur - 10), int(np.clip(dur / 12, 2, 12)))]
    t = tag(y16, st)
    if t:
        lab, rows = t
        P = np.stack([p for _, p in rows])
        ix = {l: k for k, l in enumerate(lab)}
        voice = P[:, [ix[v] for v in VOICE if v in ix]].max(1)
        r["voice_curve"] = [[round(float(s), 1), round(float(v), 2)] for (s, _), v in zip(rows, voice)]
        vs = float(np.percentile(voice, 75))
        r["voice_score"] = round(vs, 2)
        r["type"] = "vocal" if vs > 0.16 else "instrumental" if vs < 0.035 else "uncertain"
        mean = P.mean(0)
        r["tags"] = {lab[k]: round(float(mean[k]), 3) for k in np.argsort(-mean)[:14] if lab[k] not in ("Music",)}
        g = lambda *k: float(sum(mean[ix[a]] for a in k if a in ix))
        r["hints"] = dict(classical=round(g("Carnatic music", "Classical music", "Sitar", "Tabla", "Music of Asia", "Traditional music") , 3),
                          film=round(g("Music of Bollywood", "Pop music"), 3),
                          dance=round(g("Dance music", "Electronic dance music", "Techno", "House music", "Drum", "Percussion", "Drum kit"), 3),
                          soft=round(g("Sad music", "Tender music", "Ambient music", "Lullaby", "New-age music", "Piano", "Acoustic guitar", "Flute"), 3))
    else:
        r["type"], r["note"] = "unknown", "Tagging model missing (run setup). Decide vocal/instrumental from the user's words."
    if lyrics and r["type"] in ("vocal", "uncertain"):
        w = [(max(0, x["start"] - 1), min(dur, x["start"] + target + 1)) for x in wins[:2]]
        ly = transcribe(y16, w)
        if ly:
            r["lyrics"] = ly
            if r["type"] == "uncertain":
                r["type"] = "vocal" if ly["indic_chars"] >= 8 or sum(len(l["text"]) for l in ly["lines"]) > 40 else "instrumental"
                r["type_note"] = "close call: singing is faint or absent. Trust the user if they said otherwise."
            # prefer the window where a sung line starts near the cut-in point
            for x in wins:
                near = [l["t0"] for l in ly["lines"] if -0.3 < l["t0"] - x["start"] < 1.5]
                x["phrase_start"] = bool(near)
    # drive: how busy, how fast, how percussive, how much bass and sparkle (checked on veena, folk, love song, drum loop, pad)
    c = lambda x: float(np.clip(x, 0, 1))
    drive = .3 * c((dens - 1.5) / 4) + .25 * c((bpm - 75) / 65) * c(conf * 1.6) + .25 * c((perc - .05) / .1) + .2 * c((bass + hi) / .6)
    r["drive"] = round(float(drive), 2)
    r["feel"] = "energetic" if drive > 0.58 else "calm" if drive < 0.3 else "medium"
    return r
