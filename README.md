# Video Perpisahan Guru Tingkatan Enam SMK Taman Desa

**Setulus Penghargaan, Sejuta Kenangan.** Video ucapan penghargaan oleh
Muhammad Nabil Ahnaf (Alumni Pelajar Tingkatan 6 SMKTD, Founder Salam Automobile)
untuk Majlis Perpisahan Guru Tingkatan 6 SMKTD, 4 Disember 2026.

Output (`output/`), semua H.264 + AAC, 30 fps, −14 LUFS, piksel segi empat, *faststart*:

| Fail | Untuk | Spesifikasi |
|---|---|---|
| `*_WhatsApp_Penuh.mp4` | Hantar di chat WhatsApp | 720×1280, 1:42, 15 MB |
| `*_Status_Story_1of2.mp4` | Status WhatsApp / IG Story (bahagian 1) | 1080×1920, 0:51, 14.5 MB |
| `*_Status_Story_2of2.mp4` | Status WhatsApp / IG Story (bahagian 2) | 1080×1920, 0:50, 13.7 MB |
| `*_HD_1080p.mp4` | Simpanan / Google Drive / YouTube | 1080×1920, 1:42, 59 MB |

Dijana oleh `scripts/export_social.sh` daripada render induk.

## Struktur video (~102 s)

| Masa | Bahagian |
|---|---|
| 0:00 – 0:07 | Pembukaan: jalur songket, logo sekolah, tajuk *Setulus Penghargaan, Sejuta Kenangan*, swoosh emas |
| 0:06 – 0:07 | Transisi *wipe* bertepi cahaya emas ke video |
| 0:07 – 1:23 | Ucapan (sudah disunting), subtitle BM, lower-third pengenalan, label sekolah di atas |
| 1:23 – 1:32 | Mesej penghargaan |
| 1:32 – 1:42 | Kredit penyampai + logo Salam Automobile + logo sekolah |

## Suntingan ucapan (`edit/edl.json`)

Dibuang daripada rakaman asal (88 s → 75.7 s):
- "eh" ×3 dan "Ok"
- Ayat *"Seperti mana boleh tengok, sekarang ni saya sedang memandu dalam perjalanan ke Johor Bahru, Ulu Tiram"* (tidak sesuai untuk video rasmi sekolah)
- "Terima kasih" berulang selepas salam penutup
- 8 jeda tersangkut dipendekkan kepada ~0.3 s

Setiap potongan menggunakan *dissolve* 0.2 s. Potongan kandungan juga menukar
tahap *punch-in* (1.0× ↔ 1.075×) supaya *jump cut* nampak disengajakan.

## Pipeline

Aset (tidak disimpan dalam repo) dalam satu folder `assets/`: `raw.mov`, `salam_logo.png`,
`school_crest.png` (logo sekolah, latar dibuang), `fonts/`
(Cormorant Garamond & Montserrat, SIL OFL).

```bash
# 1. Suara: DeepFilterNet3 (AI noise reduction) + high-pass 100 Hz + EQ/kompresor
ffmpeg -i assets/raw.mov -vn -ac 1 -ar 48000 voice_raw.wav
python3 scripts/denoise_df3.py voice_raw.wav voice_df3.wav models/df3 20
#    (high-pass 100 Hz, EQ, de-esser, kompresor, loudnorm: lihat nota di bawah)
# 2. EDL + suara disunting
python3 scripts/build_edl.py voice_final.wav edit/edl.json
python3 scripts/assemble_voice.py voice_final.wav edit/edl.json voice_edit.wav
# 3. Muzik asli (piano + strings, digubah oleh skrip, dirender dengan FluidR3 GM)
python3 scripts/compose_music.py score.mid 101.8 7.2 82.9
fluidsynth -ni -g 0.6 -r 48000 -F music.wav /usr/share/sounds/sf2/FluidR3_GM.sf2 score.mid
# 4. Mix: muzik −17 LUFS di intro/penutup, ~18 LU di bawah suara + ducking
python3 scripts/mix_audio.py voice_edit.wav music.wav mix.wav 7.2 82.9 101.8
# 5. Gambar: HDR(HLG)→SDR, grading warm, grafik & animasi
python3 scripts/render.py assets edit/edl.json subtitles/cues.json video_only.mp4
# 6. Gabung
ffmpeg -i video_only.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k -movflags +faststart final.mp4
```

Rantaian suara selepas DF3: `butter(8, 100 Hz) high-pass` → `equalizer 130 Hz −3 dB, 250 Hz −1.5 dB,
3.2 kHz +2 dB` → `deesser` → `acompressor 2.5:1` → `loudnorm I=−16`.

Subtitle: `subtitles/cues.json` (transkrip penuh, masa rakaman asal, disemak manual)
dan `subtitles/subtitle_BM.srt` (masa video akhir).
