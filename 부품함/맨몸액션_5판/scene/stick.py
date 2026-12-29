# 뼈대만 빠르게 본다: python stick.py 결과.png 시각,시각…(이야기 시각)   위 = 카메라 쪽에서, 아래 = 위에서
import sys; sys.path.insert(0, ".")
import numpy as np, moves as mv
from PIL import Image, ImageDraw, ImageFont
W = [float(x) for x in sys.argv[2].split(",")]
w, h, sc = 430, 400, 190
im = Image.new("RGB", (w * len(W), h * 2), (16, 18, 22)); d = ImageDraw.Draw(im); ft = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 18)
az = np.radians(265)
R, F = np.array([-np.sin(az), np.cos(az), 0]), -np.array([np.cos(az), np.sin(az), 0])
for i, t in enumerate(W):
    for row in (0, 1):
        def P(v):
            v = np.asarray(v, float) - (-0.15, 0.15, 0)
            x = -(v @ R) if row == 0 else -v[0]                     # 화면은 좌우가 뒤집힌다
            return (w * i + w / 2 - (v @ R) * -sc * -1 if False else w * i + w / 2 + x * -sc * -1, (h * row + 372 - v[2] * sc) if row == 0 else (h * row + h / 2 - v[1] * sc))
        d.rectangle((w * i, h * row, w * i + w - 2, h * row + h - 2), outline=(50, 54, 62))
        for who, col in (("B", (120, 170, 255)), ("A", (255, 190, 90))):
            b = mv.body(who, t); g = lambda k: b[k][:3, 3]
            hd = mv.headc(who, t)
            for s, c2 in (("L", tuple(int(c * 0.55) for c in col)), ("R", col)):
                sd = 1 if s == "L" else -1
                hip = b["pelvis"][:3, :3] @ (np.array([0, 0.10 * sd, -0.04])) + g("pelvis")
                tip = g("hand_" + s) + b["hand_" + s][:3, 0] * 0.10
                toe = g("foot_" + s) + b["foot_" + s][:3, :3] @ mv.BALL
                d.line([P(g("uarm_" + s)), P(g("farm_" + s)), P(g("hand_" + s)), P(tip)], fill=c2, width=7 if s == "R" else 5)
                d.line([P(hip), P(g("shin_" + s)), P(g("foot_" + s)), P(toe)], fill=c2, width=5)
                q = P(tip); d.ellipse((q[0] - 8, q[1] - 8, q[0] + 8, q[1] + 8), fill=c2)
            d.line([P(g("pelvis")), P(g("chest")), P(g("neck")), P(g("head"))], fill=col, width=8)
            d.line([P(g("uarm_L")), P(g("neck")), P(g("uarm_R"))], fill=col, width=6)
            q = P(hd[:3, 3]); r = 0.1 * sc; d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), outline=col, width=4)
            n = P(hd[:3, 3] + hd[:3, 0] * 0.15); d.line([q, n], fill=(255, 255, 255), width=3)
        d.text((w * i + 8, h * row + 4), "%+.2f" % t, fill=(220, 224, 230), font=ft)
im.save(sys.argv[1]); print(im.size)
