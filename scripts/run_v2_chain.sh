#!/bin/bash
# run_v2_chain.sh — FULL WebGL capture -> flythrough_v2.mp4 -> poster + 720p.
# Chained so one background notification carries everything; explicit exit-code
# guards prevent encoding a partial capture. Resume-safe: capture_webgl.py
# skips frames that already exist in frames_webgl/.
set -u
cd ~/ray-slam-gs/jobs/bear-xmas || exit 1
LOG=logs/webgl_v2_chain.log
mkdir -p logs frames_webgl deliver

echo "=== CHAIN START $(date)" >> "$LOG"

python3 capture_webgl.py FULL >> "$LOG" 2>&1
CAP=$?
echo "CAP_EXIT:$CAP" >> "$LOG"
if [ "$CAP" -ne 0 ]; then
    echo "=== ABORTED: capture failed; re-run script to resume from existing frames" >> "$LOG"
    tail -5 "$LOG"
    exit "$CAP"
fi

# Master encode: 24fps, quality-first crf 17, yuv420p + faststart for compat
ffmpeg -y -v error -framerate 24 -i frames_webgl/frame_%05d.jpg \
    -c:v libx264 -crf 17 -preset medium -pix_fmt yuv420p -movflags +faststart \
    deliver/flythrough_v2.mp4 >> "$LOG" 2>&1
ENC=$?
echo "ENC_EXIT:$ENC" >> "$LOG"
if [ "$ENC" -ne 0 ]; then
    echo "=== ENCODE FAILED" >> "$LOG"
    tail -5 "$LOG"
    exit "$ENC"
fi

# Poster (t=30s) + 720p phone-friendly preview
ffmpeg -y -v error -ss 30 -i deliver/flythrough_v2.mp4 -frames:v 1 -q:v 2 \
    deliver/flythrough_v2_poster.jpg >> "$LOG" 2>&1
ffmpeg -y -v error -i deliver/flythrough_v2.mp4 -vf scale=1280:720 \
    -c:v libx264 -crf 23 -preset veryfast -movflags +faststart \
    deliver/flythrough_v2_720p.mp4 >> "$LOG" 2>&1
echo "PREP_EXIT:$?" >> "$LOG"

# Sanity: duration ~83.25s, 1998 frames, 1920x1080
ffprobe -v error -show_entries format=duration \
    -show_entries stream=nb_frames,width,height \
    -of default=noprint_wrappers=1 deliver/flythrough_v2.mp4 >> "$LOG" 2>&1
ls -la deliver/flythrough_v2* >> "$LOG" 2>&1

echo "=== CHAIN DONE $(date)" >> "$LOG"
tail -8 "$LOG"
