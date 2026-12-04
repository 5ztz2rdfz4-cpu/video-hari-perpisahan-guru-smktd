#!/usr/bin/env bash
# Export phone-friendly versions of the finished video.
#
# Usage: scripts/export_social.sh <video_only.mp4> <mix.wav> <out_dir>
#
#   *_WhatsApp_Penuh.mp4        full video, 720x1280, < 15 MB (WhatsApp chat limit is ~16 MB)
#   *_Status_Story_1of2.mp4     0:00-0:51, 1080x1920, < 15 MB, under 60 s (WhatsApp Status / IG Story)
#   *_Status_Story_2of2.mp4     0:51-end,  1080x1920, < 15 MB, under 60 s
#   *_HD_1080p.mp4              full video, 1080x1920, H.264 High@4.0, for Drive / YouTube / archive
#
# All files: H.264 yuv420p, square pixels, 30 fps CFR, AAC-LC 44.1 kHz stereo,
# moov atom at the front (faststart): the most widely accepted MP4 profile on phones.
set -euo pipefail
V="$1"; A="$2"; OUT="$3"
NAME="Video_Perpisahan_Guru_T6_SMKTD"
SPLIT=51.32       # between "...hanya tinggal kenangan." and "Terima kasih cikgu sekali lagi"
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$V")
TMP=$(mktemp -d)
mkdir -p "$OUT"
COMMON=(-pix_fmt yuv420p -r 30 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv
        -c:a aac -b:a 128k -ar 44100 -ac 2 -movflags +faststart -map_metadata -1)

enc() {  # enc <out> <vbitrate> <maxrate> <profile> <level> <vf> <af> [input options...]
  local out=$1 br=$2 mx=$3 prof=$4 lvl=$5 vf=$6 af=$7; shift 7
  local x264=(-c:v libx264 -preset slow -b:v "$br" -maxrate "$mx" -bufsize "$mx" -profile:v "$prof" -level:v "$lvl"
              -g 60 -keyint_min 30 -sc_threshold 0 -x264-params "ref=3")
  ffmpeg -v error -y "$@" -i "$V" -an -vf "$vf" "${x264[@]}" -pass 1 -passlogfile "$TMP/p" -f null /dev/null
  # repeat the input options for the audio input so both streams are cut identically
  ffmpeg -v error -y "$@" -i "$V" "$@" -i "$A" -map 0:v -map 1:a -vf "$vf" -af "$af" "${x264[@]}" \
    -pass 2 -passlogfile "$TMP/p" "${COMMON[@]}" -shortest "$out"
  echo "$(basename "$out"): $(du -h "$out" | cut -f1), $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$out") s"
}

SQ="setsar=1"
# full video for WhatsApp chat
enc "$OUT/${NAME}_WhatsApp_Penuh.mp4" 1050k 1600k main 3.1 \
    "scale=720:1280:flags=lanczos,$SQ" "anull"
# two parts for Status / Story
P2=$(python3 -c "print(round($DUR-$SPLIT,3))")
enc "$OUT/${NAME}_Status_Story_1of2.mp4" 2100k 3500k high 4.0 \
    "$SQ,fade=t=out:st=$(python3 -c "print($SPLIT-0.35)"):d=0.35" "afade=t=out:st=$(python3 -c "print($SPLIT-0.12)"):d=0.12" \
    -t "$SPLIT"
enc "$OUT/${NAME}_Status_Story_2of2.mp4" 2100k 3500k high 4.0 \
    "$SQ,fade=t=in:st=0:d=0.35" "afade=t=in:st=0:d=0.06" \
    -ss "$SPLIT" -t "$P2"
# full HD archive copy
enc "$OUT/${NAME}_HD_1080p.mp4" 4500k 7000k high 4.0 "$SQ" "anull"
rm -rf "$TMP"
