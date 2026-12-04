"""Mix the cleaned voice with the music bed.

Usage: python3 mix_audio.py <voice_clean.wav> <music.wav> <out.wav> <v0> <speech_end> <total>

* voice is placed at v0 (timeline seconds);
* music sits ~-17 LUFS in the intro and the closing and drops to
  ~18 LU below the voice while he speaks, with extra gentle ducking on
  every phrase (smooth envelope, no pumping);
* final loudness -14 LUFS integrated, true peak <= -1 dBTP (social media).
"""
import subprocess
import sys

import numpy as np
import scipy.signal as sg
import soundfile as sf

VOICE, MUSIC, OUT = sys.argv[1:4]
V0, SP_END, TOTAL = map(float, sys.argv[4:7])
SR = 48000


def load(p):
    x, sr = sf.read(p, always_2d=True)
    assert sr == SR, (p, sr)
    return x.astype(np.float64)


def lufs(x):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", str(x.shape[1]), "-i", "-",
                          "-af", "ebur128", "-f", "null", "-"], input=x.astype(np.float32).tobytes(), capture_output=True).stderr.decode()
    line = [l for l in out.splitlines() if l.strip().startswith("I:")][-1]
    return float(line.split()[1])


def db(g):
    return 10 ** (g / 20)


n = int(TOTAL * SR)
voice = load(VOICE).mean(1)
music = load(MUSIC)
if music.shape[0] < n:
    music = np.pad(music, ((0, n - music.shape[0]), (0, 0)))
music = music[:n]

# --- music EQ: leave room for the voice (gentle dip 1-4 kHz, trim sub-bass)
sos_hp = sg.butter(2, 45, "highpass", fs=SR, output="sos")
music = sg.sosfiltfilt(sos_hp, music, axis=0)
b, a = sg.iirpeak(2200, 0.7, fs=SR)                      # isolate presence band...
pres = sg.filtfilt(b, a, music, axis=0)
music = music - pres * (1 - db(-3.5))                   # ...and pull it down 3.5 dB

# --- voice on the timeline
vt = np.zeros(n)
i0 = int(V0 * SR)
vt[i0:i0 + len(voice)] = voice[: n - i0]

# --- static music levels per section (set relative to the voice)
v_l = lufs(np.stack([voice, voice], 1))
m_l = lufs(music)
m_intro = lufs(music[: int(V0 * SR)])
m_outro = lufs(music[int((SP_END + 1) * SR):])
target = -17.0                     # intro / closing music level
under_target = v_l - 18.0          # music bed ~18 LU under the voice (~22 LU on words)
g_intro = target - m_intro
g_outro = target - m_outro
g_under = under_target - m_l
t = np.arange(n) / SR


def ramp(t, a, b):
    return 0.5 - 0.5 * np.cos(np.pi * np.clip((t - a) / (b - a), 0, 1))


env_db = g_intro + (g_under - g_intro) * ramp(t, V0 - 1.2, V0 + 0.6) + (g_outro - g_under) * ramp(t, SP_END + 0.3, SP_END + 2.5)

# --- phrase ducking: a further -4 dB while words are being spoken
frame = int(0.02 * SR)
rms = np.sqrt(np.convolve(vt ** 2, np.ones(frame) / frame, mode="same"))
active = (20 * np.log10(rms + 1e-9) > -38).astype(float)
# smooth: fast-ish attack (120 ms), slow release (600 ms)
d = 0.0
dec = active[::48]                         # 1 kHz control rate
duck_c = np.empty(len(dec))
ka, kr = 1 - np.exp(-1 / (0.12 * 1000)), 1 - np.exp(-1 / (0.6 * 1000))
for i, x in enumerate(dec):
    d += (x - d) * (ka if x > d else kr)
    duck_c[i] = d
duck = np.interp(np.arange(n), np.arange(len(dec)) * 48, duck_c)
env_db = env_db - 4.0 * duck

music = music * db(env_db)[:, None]

mix = music + vt[:, None]
# final fade out with the picture
fo = ramp(t, TOTAL - 1.6, TOTAL - 0.1)
mix *= (1 - fo)[:, None]

# --- loudness to -14 LUFS, then true-peak limit via ffmpeg
g = -14.0 - lufs(mix)
mix *= db(g)
tmp = OUT + ".pre.wav"
sf.write(tmp, mix.astype(np.float32), SR, subtype="FLOAT")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af",
                "alimiter=limit=0.84:attack=3:release=60:level=disabled,aresample=48000",
                "-c:a", "pcm_s24le", OUT], check=True)
print(f"voice {v_l:.1f} LUFS, music raw {m_l:.1f}, gains intro {g_intro:.1f} / under {g_under:.1f} / outro {g_outro:.1f} dB, final gain {g:.1f} dB")
