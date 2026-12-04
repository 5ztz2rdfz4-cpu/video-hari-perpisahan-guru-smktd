"""Write the subtitles as an .srt timed to the final edited video.

Usage: python3 export_srt.py <edl.json> <cues.json> <out.srt> [v0=7.2]
"""
import json
import sys

edl_path, cues_path, out = sys.argv[1:4]
V0 = float(sys.argv[4]) if len(sys.argv) > 4 else 7.2
segs = json.load(open(edl_path))["keep"]
starts = [0.0]
for a, b in segs:
    starts.append(starts[-1] + b - a)


def raw_to_out(r):
    for i, (a, b) in enumerate(segs):
        if a <= r <= b:
            return starts[i] + r - a
        if r < a:
            return starts[i]
    return starts[-1]


def ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


n = 0
with open(out, "w", encoding="utf-8") as f:
    for a, b, txt in json.load(open(cues_path)):
        oa, ob = raw_to_out(a), raw_to_out(b)
        if ob - oa < 0.3:
            continue
        n += 1
        f.write(f"{n}\n{ts(V0 + oa)} --> {ts(V0 + ob)}\n{txt}\n\n")
print(n, "cues")
