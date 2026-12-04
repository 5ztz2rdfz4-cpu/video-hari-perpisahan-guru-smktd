"""Build the edit decision list (which parts of the raw clip are kept).

Usage: python3 build_edl.py <voice_clean.wav> <edl.json>

1. Explicit removals (raw-clip seconds), chosen with the client:
   - filler "eh" (x3) and "Ok"
   - the joke about inviting the teachers to his wedding ("Cikgu-cikgu jangan
     risaulah. Kalau saya panjang umur, ada jodoh, saya jemput cikgu semua.")
   - the sentence about recording while driving (not suitable for an
     official school video)
   - the repeated "Terima kasih" after the closing salam
2. Hesitation pauses longer than MAX_PAUSE inside what is kept are
   shortened to KEEP_PAUSE, using voice activity on the cleaned track.
Every explicit cut point sits in a gap between words (checked on the
20 ms energy envelope of the cleaned voice), so no word is clipped.
"""
import json
import sys

import numpy as np
import soundfile as sf

VOICE, OUT = sys.argv[1:3]
RAW_DUR = 88.07

REMOVE = [  # (start, end, reason) - cut points checked by hand on the energy envelope
    (1.86, 2.60, 'filler "eh"'),
    (7.70, 8.44, 'filler "eh"'),
    (23.04, 29.24, 'driving sentence + filler "eh"'),
    (77.30, 82.06, 'wedding-invitation joke + filler "Ok"'),
    (86.36, RAW_DUR, 'repeated "Terima kasih" at the end'),
]
MAX_PAUSE = 0.55     # pauses longer than this are hesitations...
KEEP_PAUSE = 0.32    # ...and are shortened to this

x, sr = sf.read(VOICE)
x = x if x.ndim == 1 else x.mean(1)
hop = int(0.02 * sr)
nfr = len(x) // hop
db = np.array([10 * np.log10(np.mean(x[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(nfr)])
thr = np.percentile(db, 12) + 9
silent = db < thr


# 1) explicit removals -> keep list
keep = []
cur = 0.0
for a, b, _ in REMOVE:
    if a > cur:
        keep.append([cur, a])
    cur = b
if cur < RAW_DUR:
    keep.append([cur, RAW_DUR])

# 2) shorten long silent runs inside kept segments
runs = []
i = 0
while i < nfr:
    if silent[i]:
        j = i
        while j < nfr and silent[j]:
            j += 1
        runs.append((i * 0.02, j * 0.02))
        i = j
    else:
        i += 1

final = []
tightened = []
for a, b in keep:
    seg_cuts = []
    for s, e in runs:
        s2, e2 = max(s, a), min(e, b)
        if e2 - s2 > MAX_PAUSE and s2 > a + 0.05 and e2 < b - 0.05:
            # keep half the short pause each side of the cut
            seg_cuts.append((s2 + KEEP_PAUSE / 2, e2 - KEEP_PAUSE / 2))
            tightened.append((round(s2, 2), round(e2, 2)))
    p = a
    for s, e in seg_cuts:
        final.append([round(p, 3), round(s, 3)])
        p = e
    final.append([round(p, 3), round(b, 3)])

dur = sum(b - a for a, b in final)
json.dump({"keep": final, "removed": [[a, b, r] for a, b, r in REMOVE], "tightened_pauses": tightened,
           "duration": round(dur, 3)}, open(OUT, "w"), indent=1)
print(f"{len(final)} segments, {dur:.2f}s (from {RAW_DUR}s); pauses tightened: {tightened}")
