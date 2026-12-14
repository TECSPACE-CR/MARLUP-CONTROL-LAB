import sys, re, json, wave
import numpy as np

wav, srt, out = sys.argv[1:4]
w = wave.open(wav)
fs = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768

txt = open(srt, encoding="utf-8").read()
blocks = re.findall(r"\d+\s*\n(\d\d):(\d\d):(\d\d),(\d+) --> (\d\d):(\d\d):(\d\d),(\d+)\s*\n(.*?)(?:\n\n|\Z)", txt, re.S)


def t(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def f0_frames(seg):
    N = int(0.04 * fs); H = int(0.01 * fs)
    f0s = []
    lo, hi = int(fs / 350), int(fs / 70)
    for i in range(0, len(seg) - N, H):
        fr = seg[i:i + N] * np.hanning(N)
        if np.sqrt(np.mean(fr ** 2)) < 0.01:
            continue
        ac = np.correlate(fr, fr, "full")[N - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        k = lo + np.argmax(ac[lo:hi])
        if ac[k] > 0.45:
            f0s.append(fs / k)
    return f0s


res = []
for b in blocks:
    a, e = t(*b[0:4]), t(*b[4:8])
    f = f0_frames(x[int(a * fs):int(e * fs)])
    res.append({"start": a, "end": e, "text": " ".join(b[8].split()),
                "f0": float(np.median(f)) if len(f) >= 5 else None, "n": len(f)})
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
for r in res:
    print(f"{int(r['start']//60):02d}:{int(r['start']%60):02d}  {r['f0'] and round(r['f0']):>5}  {r['text'][:60]}")
