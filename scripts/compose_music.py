"""Compose an original, gentle piano + strings underscore as MIDI.

Usage: python3 compose_music.py <out.mid> <total_seconds> <speech_start> <speech_end>

The piece is written to sit *under* a spoken voice:
  * piano right hand stays above ~C5, left hand below ~C3, leaving the
    300 Hz - 3 kHz speech band mostly free;
  * strings enter softly and swell only in the intro and the closing,
    where nobody is speaking.
"""
import random
import sys

import mido

random.seed(7)

OUT, TOTAL, SP_START, SP_END = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])

BARS = 30
BAR_SEC = TOTAL / (BARS + 0.6)          # leave the last chord room to ring
BPM = 4 * 60 / BAR_SEC
TPB = 480                               # ticks per beat
TRANSPOSE = 2                           # C -> D major, warm and bright

# chord name -> (bass root midi, chord tones as semitones above C4=60)
CH = {
    "C":    (36, [0, 4, 7]),
    "G/B":  (35, [-5, -1, 2]),
    "Am":   (33, [-3, 0, 4]),
    "F":    (29, [-7, -3, 0]),
    "Dm7":  (38, [2, 5, 9, 12]),
    "G":    (31, [-5, -1, 2]),
    "Em":   (28, [-8, -5, -1]),
    "Fmaj7": (29, [-7, -3, 0, 4]),
    "Gsus": (31, [-5, 0, 2]),
    "Csus2": (36, [0, 2, 7]),
}
PROG = ["C", "G/B", "Am", "F",            # 1-4   opening title
        "C", "G/B", "Am", "Fmaj7",        # 5-8   speech begins
        "Dm7", "G", "Em", "Am",           # 9-12
        "Fmaj7", "G", "C", "C",           # 13-16
        "Am", "Em", "F", "C",             # 17-20
        "Dm7", "Gsus", "G", "Am",         # 21-24
        "Fmaj7", "G", "Em", "Am",         # 25-28 closing message
        "Fmaj7", "Csus2"]                 # 29-30 credit, final chord
assert len(PROG) == BARS

# simple singing melody for the bars where no one speaks (scale degrees, C major, octave 5)
MELODY = {
    0: [(0, 2, 76), (2, 2, 74)],
    1: [(0, 3, 74), (3, 1, 71)],
    2: [(0, 2, 72), (2, 2, 76)],
    3: [(0, 4, 72)],
}
# closing phrase: placed on the bars that start after the voice has finished,
# keeping its ending (the final cadence) when fewer bars are available
OUTRO_PHRASE = [[(0, 2, 76), (2, 1, 77), (3, 1, 76)],
                [(0, 2, 74), (2, 2, 71)],
                [(0, 2, 71), (2, 2, 79)],
                [(0, 3, 76), (3, 1, 74)],
                [(0, 2, 72), (2, 2, 74)],
                [(0, 4, 72)]]


first_free = next(b for b in range(BARS) if b * BAR_SEC >= SP_END + 0.3)
avail = BARS - first_free
for k, mel in enumerate(OUTRO_PHRASE[-avail:] if avail > 0 else []):
    MELODY[first_free + k] = mel


def sec_to_tick(s):
    return int(round(s / (60 / BPM) * TPB))


def bar_time(b):
    return b * BAR_SEC


def speaking(t):
    return SP_START - 0.5 < t < SP_END + 0.5


events = {0: [], 1: [], 2: []}  # piano, strings, cello


def note(ch, t_sec, dur_sec, pitch, vel):
    t0 = max(0, sec_to_tick(t_sec + random.uniform(-0.008, 0.012)))
    t1 = sec_to_tick(t_sec + dur_sec)
    events[ch].append((t0, mido.Message("note_on", channel=ch, note=pitch + TRANSPOSE, velocity=int(max(1, min(127, vel))))))
    events[ch].append((t1, mido.Message("note_off", channel=ch, note=pitch + TRANSPOSE, velocity=0)))


def cc(ch, t_sec, ctrl, val):
    events[ch].append((sec_to_tick(t_sec), mido.Message("control_change", channel=ch, control=ctrl, value=int(val))))


beat = BAR_SEC / 4
for b, name in enumerate(PROG):
    t = bar_time(b)
    bass, rel = CH[name]
    tones = [60 + x for x in rel]
    mid_speech = speaking(t + BAR_SEC / 2)
    last = b == BARS - 1

    # sustain pedal: lift and re-press at each bar
    cc(0, max(0, t - 0.03), 64, 0)
    cc(0, t + 0.02, 64, 100)

    # left hand: low root + fifth (octave 2)
    lh_vel = 40 if mid_speech else 52
    note(0, t, BAR_SEC * (2.5 if last else 0.98), bass, lh_vel + random.randint(-3, 3))
    note(0, t + beat * 2, BAR_SEC * 0.48, bass + 7, lh_vel - 8)

    # right hand: rising broken chord in octave 5-6 (8th notes), sparser while speaking
    rh = sorted(set([p + 12 for p in tones] + [tones[0] + 24]))
    pattern = [0, 1, 2, 3, 2, 1, 2, 3] if not mid_speech else [0, None, 2, None, 3, None, 2, None]
    if last:
        pattern = [0, 1, 2, 3, None, None, None, None]
    for i, idx in enumerate(pattern):
        if idx is None:
            continue
        p = rh[min(idx, len(rh) - 1)]
        accent = 6 if i in (0, 4) else 0
        vel = (30 if mid_speech else 42) + accent + random.randint(-4, 4)
        note(0, t + i * beat / 2, beat * (6 if last else 1.6), p, vel)

    # melody on top where no one speaks
    for (st, ln, p) in MELODY.get(b, []):
        if speaking(t + st * beat):
            continue
        note(0, t + st * beat, ln * beat * 1.05, p + 12 if p < 72 else p, 58 + random.randint(-4, 4))

    # strings pad (close voicing octave 3-4) from bar 2, cello root from bar 5
    if b >= 1:
        v = [p - 12 for p in tones]
        for p in v:
            note(1, t, BAR_SEC * (2.6 if last else 1.0), p + 12, 70)
    if b >= 4:
        note(2, t, BAR_SEC * (2.6 if last else 1.0), bass + 12, 64)

# expression (CC11) curves for strings/cello: soft under speech, swell in intro/outro
steps = 8
for b in range(BARS + 1):
    for k in range(steps):
        tt = bar_time(b) + k * BAR_SEC / steps
        if tt > TOTAL:
            break
        if tt < SP_START:            # intro swell
            e = 40 + 45 * min(1, tt / max(0.1, SP_START - 1))
        elif tt < SP_START + 3:      # settle under the voice
            e = 85 - (85 - 48) * (tt - SP_START) / 3
        elif tt < SP_END:
            e = 48
        elif tt < SP_END + 4:        # bloom into the closing
            e = 48 + (92 - 48) * (tt - SP_END) / 4
        else:
            e = 92 - max(0, tt - (TOTAL - 5)) * 14
        e = max(0, min(127, e))
        cc(1, tt, 11, e)
        cc(2, tt, 11, max(0, e - 10))

mid = mido.MidiFile(ticks_per_beat=TPB)
meta = mido.MidiTrack()
meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM), time=0))
mid.tracks.append(meta)
programs = {0: 0, 1: 49, 2: 42}       # Acoustic Grand, Slow Strings, Cello
setup = {0: [(7, 100), (91, 70), (93, 0)], 1: [(7, 78), (91, 90), (93, 30), (11, 40)], 2: [(7, 70), (91, 80), (93, 20), (11, 30)]}
for ch, evs in events.items():
    tr = mido.MidiTrack()
    tr.append(mido.Message("program_change", channel=ch, program=programs[ch], time=0))
    for c, v in setup[ch]:
        tr.append(mido.Message("control_change", channel=ch, control=c, value=v, time=0))
    evs.sort(key=lambda e: (e[0], 0 if e[1].type == "note_off" else 1))
    last = 0
    for tick, msg in evs:
        tr.append(msg.copy(time=tick - last))
        last = tick
    mid.tracks.append(tr)
mid.save(OUT)
print(f"BPM {BPM:.2f}, bar {BAR_SEC:.3f}s, length ~{mid.length:.1f}s")
