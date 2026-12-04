"""Cut the cleaned voice track according to the EDL.

Usage: python3 assemble_voice.py <voice_clean.wav> <edl.json> <out.wav>

Every join gets a short equal-power crossfade so cuts are inaudible.
"""
import json
import sys

import numpy as np
import soundfile as sf

src, edl_path, dst = sys.argv[1:4]
x, sr = sf.read(src, always_2d=True)
x = x.mean(1)
segs = json.load(open(edl_path))["keep"]
XF = int(0.03 * sr)

out = np.zeros(0)
for a, b in segs:
    s = x[max(0, int(a * sr) - XF // 2): min(len(x), int(b * sr) + XF // 2)]
    if len(out) == 0:
        out = s.copy()
        continue
    k = np.linspace(0, np.pi / 2, XF)
    tail = out[-XF:] * np.cos(k) + s[:XF] * np.sin(k)
    out = np.concatenate([out[:-XF], tail, s[XF:]])
sf.write(dst, out.astype(np.float32), sr, subtype="FLOAT")
print(f"{len(segs)} segments -> {len(out) / sr:.2f}s")
