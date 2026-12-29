#!/bin/bash
# sheet.sh 파일.blend 결과.png 너비 높이 표본 열 프레임,프레임…   고른 장을 세 갈래로 나눠 그려 한 장에 편다
B="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"; S="$(cygpath -m "${TMPDIR:-/tmp}")"
O=$S/peek_$$; mkdir -p "$O"; IFS=',' read -ra A <<< "$7"; n=${#A[@]}; g=("" "" "")
for i in "${!A[@]}"; do k=$(( i * 3 / n )); g[$k]="${g[$k]:+${g[$k]},}${A[$i]}"; done
for k in 0 1 2; do [ -n "${g[$k]}" ] && "$B" -b "$1" -P peek.py -- "$O" $3 $4 $5 "${g[$k]}" > "$O/log$k.txt" 2>&1 & done; wait
grep -hiE "error|traceback" "$O"/log*.txt | head -5
PYTHONUTF8=1 python - "$O" "$2" $6 "$7" <<'PY'
import sys
from PIL import Image, ImageDraw, ImageFont
o, dst, c, fr = sys.argv[1], sys.argv[2], int(sys.argv[3]), [int(x) for x in sys.argv[4].split(",")]
L = [Image.open("%s/f%03d.png" % (o, f)).convert("RGB") for f in fr]; w, h = L[0].size; r = -(-len(L) // c)
s = Image.new("RGB", (c * w + (c - 1) * 6, r * h + (r - 1) * 6), (90, 90, 90)); ft = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", max(12, h // 16))
for i, (f, x) in enumerate(zip(fr, L)):
    ImageDraw.Draw(x).text((6, 3), "%d  %.2f초" % (f, (f - 1) / 24), fill=(255, 210, 90), font=ft); s.paste(x, ((i % c) * (w + 6), (i // c) * (h + 6)))
s.save(dst); print(s.size)
PY
rm -rf "$O"
