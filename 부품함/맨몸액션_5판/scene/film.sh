#!/bin/bash
# 최종 그리기: 완성 화면 세 갈래 + 밖에서 본 화면 → 영상 두 개
cd "$(dirname "$0")"; B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"; S=$(date +%s)
mkdir -p ../out/frames ../out/outside ../out/explain
for k in 0 1 2; do "$B" -b ../out/film.blend -P render.py -- ../out/frames $k 3 > ../out/r$k.log 2>&1 & done
"$B" -b ../out/film.blend -P render.py -- ../out/outside 0 1 outside > ../out/r9.log 2>&1 &
wait; grep -hiE "error|traceback" ../out/r?.log | head -3; rm -f ../out/r?.log
for k in 0 1 2 3; do PYTHONUTF8=1 python explain.py $k 4 & done; wait; cd ..
ffmpeg -y -v error -framerate 24 -i out/frames/%04d.png -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p -movflags +faststart 블록아웃_맨몸액션_5초.mp4 &
ffmpeg -y -v error -framerate 24 -i out/explain/%04d.png -c:v libx264 -preset medium -crf 15 -pix_fmt yuv420p -movflags +faststart 촬영_설명_5초.mp4 &
wait; echo "끝 $(( $(date +%s)-S ))초"; find out/frames -name "*.png" -newermt "-4 minutes" | wc -l; find out/outside -name "*.png" -newermt "-4 minutes" | wc -l
for f in 블록아웃_맨몸액션_5초.mp4 촬영_설명_5초.mp4; do ffprobe -v error -select_streams v -show_entries stream=width,height,nb_frames,duration -of csv=p=0 "$f"; done
