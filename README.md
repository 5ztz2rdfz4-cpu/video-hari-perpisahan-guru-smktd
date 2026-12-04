# Video Perpisahan Guru Tingkatan Enam SMK Taman Desa

**Setulus Penghargaan, Sejuta Kenangan.** Video ucapan penghargaan oleh
Muhammad Nabil Ahnaf (Alumni Pelajar Tingkatan 6 SMKTD, Founder Salam Automobile)
untuk Majlis Perpisahan Guru Tingkatan 6 SMKTD, 4 Disember 2026.

Output (`output/`): **satu video sahaja**, `Video_Perpisahan_Guru_T6_SMKTD.mp4`
(+ subtitle `.srt`), dijana oleh `scripts/export_social.sh` daripada render induk:

- 1:29 (bawah had 90 s Status WhatsApp), satu fail, tidak dipecahkan
- 720×1280 (9:16), < 15 MB (had media chat WhatsApp ~16 MB)
- H.264 Main@3.1, 30 fps, piksel segi empat, AAC 128k, −14 LUFS, *faststart*

## Struktur video (~89 s)

| Masa | Bahagian |
|---|---|
| 0:00 – 0:05 | Pembukaan: jalur songket, logo sekolah, tajuk *Setulus Penghargaan, Sejuta Kenangan*, swoosh emas |
| 0:04.5 – 0:05.5 | Transisi *wipe* bertepi cahaya emas ke video |
| 0:05.5 – 1:17 | Ucapan (sudah disunting), subtitle BM, lower-third pengenalan, label sekolah di atas |
| 1:17 – 1:24 | Mesej penghargaan |
| 1:24 – 1:29 | Kredit penyampai + logo Salam Automobile + logo sekolah |

## Suntingan ucapan (`edit/edl.json`)

Dibuang daripada rakaman asal (88 s → 71.6 s):
- "eh" ×3 dan "Ok"
- Gurauan *"Cikgu-cikgu jangan risaulah. Kalau saya panjang umur, ada jodoh, saya jemput cikgu semua."*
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
python3 scripts/compose_music.py score.mid 88.98 5.5 77.08
fluidsynth -ni -g 0.6 -r 48000 -F music.wav /usr/share/sounds/sf2/FluidR3_GM.sf2 score.mid
# 4. Mix: muzik −17 LUFS di intro/penutup, ~18 LU di bawah suara + ducking
python3 scripts/mix_audio.py voice_edit.wav music.wav mix.wav 5.5 77.08 88.98
# 5. Gambar: HDR(HLG)→SDR, grading warm, grafik & animasi
python3 scripts/render.py assets edit/edl.json subtitles/cues.json video_only.mp4
# 6. Gabung + export satu fail mesra telefon
scripts/export_social.sh video_only.mp4 mix.wav output/
```

Rantaian suara selepas DF3: `butter(8, 100 Hz) high-pass` → `equalizer 130 Hz −3 dB, 250 Hz −1.5 dB,
3.2 kHz +2 dB` → `deesser` → `acompressor 2.5:1` → `loudnorm I=−16`.

Subtitle: `subtitles/cues.json` (transkrip penuh, masa rakaman asal, disemak manual)
dan `subtitles/subtitle_BM.srt` (masa video akhir).
