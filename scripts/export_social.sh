#!/usr/bin/env bash
# Export the finished video as ONE phone-friendly file.
#
# Usage: scripts/export_social.sh <video_only.mp4> <mix.wav> <out_dir>
#
#   Video_Perpisahan_Guru_T6_SMKTD.mp4
#     - whole video in one piece (< 90 s: the WhatsApp Status limit)
#     - 720x1280 (9:16), < 15 MB (WhatsApp chat media limit is ~16 MB)
#     - H.264 Main@3.1 yuv420p, square pixels, 30 fps CFR, bt709 tags,
#       AAC-LC 128 kb/s 44.1 kHz stereo, moov atom at the front (faststart):
#       the most widely accepted MP4 profile on phones and social apps.
set -euo pipefail
V="$1"; A="$2"; OUT="$3"
NAME="Video_Perpisahan_Guru_T6_SMKTD"
TARGET_MB=14.6
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$V")
# video bitrate that lands the file at TARGET_MB, after 128k audio and ~1.5 % container overhead
VBR=$(python3 -c "print(int($TARGET_MB*8*1024*1024/$DUR/1.015/1000 - 128))")k
TMP=$(mktemp -d)
mkdir -p "$OUT"
X264=(-c:v libx264 -preset slower -b:v "$VBR" -maxrate 2500k -bufsize 3000k -profile:v main -level:v 3.1
      -g 60 -keyint_min 30 -sc_threshold 0 -x264-params "ref=3:aq-mode=3" -pix_fmt yuv420p -r 30)
VF="scale=720:1280:flags=lanczos,setsar=1"
ffmpeg -v error -y -i "$V" -an -vf "$VF" "${X264[@]}" -pass 1 -passlogfile "$TMP/p" -f null /dev/null
ffmpeg -v error -y -i "$V" -i "$A" -map 0:v -map 1:a -vf "$VF" "${X264[@]}" -pass 2 -passlogfile "$TMP/p" \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -c:a aac -b:a 128k -ar 44100 -ac 2 -movflags +faststart -map_metadata -1 -shortest "$OUT/$NAME.mp4"
rm -rf "$TMP"
echo "$NAME.mp4: $(du -h "$OUT/$NAME.mp4" | cut -f1), $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT/$NAME.mp4") s, video $VBR"
