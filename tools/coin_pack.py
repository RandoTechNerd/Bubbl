"""Pack the frames tools/coin_frames.mjs rendered into the bubble's coin assets (mag/coin_frames/).

    python tools/coin_pack.py <frames dir> [--size 384] [--quality 70] [--fps 48] [--variations 2]

Each toss becomes one file of WebP frames back to back (<finish>_<outcome>_<n>.bin) with the offsets in index.json,
plus one rest frame per finish and face. The bubble reads them all at start (compressed, a few MB) and decodes a
frame only when it is about to show it.
"""
import argparse, io, json, os, sys
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("frames"); ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mag", "coin_frames"))
ap.add_argument("--size", type=int, default=320); ap.add_argument("--quality", type=int, default=68)
ap.add_argument("--fps", type=int, default=48); ap.add_argument("--variations", type=int, default=2)   # at most 2 per face (keeps it under 10 MB)
a = ap.parse_args()
meta = json.load(open(os.path.join(a.frames, "meta.json"), encoding="utf-8"))
os.makedirs(a.out, exist_ok=True)
for f in os.listdir(a.out):
    if f.endswith((".bin", ".webp")) or f == "index.json": os.remove(os.path.join(a.out, f))


def webp(path):
    b = io.BytesIO()
    Image.open(path).convert("RGBA").resize((a.size, a.size), Image.LANCZOS).save(b, "WEBP", quality=a.quality, method=4)
    return b.getvalue()


index = {"fps": a.fps, "flight_ms": meta["flight_ms"], "bounce_ms": meta["bounce_ms"], "size": a.size, "coin_frac": meta["coin_css"] / meta["size_css"], "tosses": [], "rest": {}}
src_fps = meta["fps"]; total = 0
for t in meta["tosses"]:
    if int(t["name"].rsplit("_", 1)[1]) >= a.variations:
        continue
    n_out = round((meta["flight_ms"] + meta["bounce_ms"]) / 1000 * a.fps) + 1
    blobs = [webp(os.path.join(a.frames, t["name"], f"{min(t['frames'] - 1, round(i * src_fps / a.fps)):03d}.png")) for i in range(n_out)]
    offs, pos = [], 0
    with open(os.path.join(a.out, t["name"] + ".bin"), "wb") as fh:
        for b in blobs:
            fh.write(b); offs.append([pos, len(b)]); pos += len(b)
    total += pos
    index["tosses"].append({"name": t["name"], "finish": t["finish"], "outcome": t["outcome"], "frames": offs})
    print(f"{t['name']}: {n_out} frames, {pos / 1024:.0f} KB")
for f in ("silver", "gold", "copper"):
    for o in ("heads", "tails"):
        p = os.path.join(a.frames, f"{f}_{o}_rest.png")
        if os.path.exists(p):
            b = webp(p); open(os.path.join(a.out, f"{f}_{o}_rest.webp"), "wb").write(b); total += len(b); index["rest"][f"{f}_{o}"] = f"{f}_{o}_rest.webp"
json.dump(index, open(os.path.join(a.out, "index.json"), "w"), indent=1)
print(f"total {total / 1024 / 1024:.1f} MB in {a.out}")
