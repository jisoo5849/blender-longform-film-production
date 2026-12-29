# -*- coding: utf-8 -*-
"""왼쪽: 완성 화면, 오른쪽 위: 밖에서 본 촬영 모습, 오른쪽 아래: 지금 무슨 연출인지. 셋을 한 장씩 붙인다. 쓰기: python explain.py 갈래 갈래수"""
import os, sys
from PIL import Image, ImageDraw, ImageFont
import common as cm, shot as sh
k, n = int(sys.argv[1]), int(sys.argv[2])
O = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out")
os.makedirs(O + "/explain", exist_ok=True)
F = lambda s, b=False: ImageFont.truetype("C:/Windows/Fonts/malgun%s.ttf" % ("bd" if b else ""), s)  # noqa: E731
STEP = [(0.00, "1  와이드샷", "제 속도", "비 오는 도로 위. 크게 휘두른 팔 밑으로 피한다", "카메라는 옆으로 천천히 흐른다"),
        (0.66, "2  오른팔을 당긴다", "제 속도 → 3분의 1", "뒷발에 체중을 싣고, 오른 주먹을 귀 옆까지 당긴다", "카메라가 두 사람 허리 위까지 다가간다"),
        (1.30, "3  힘을 실어 뻗는다", "3분의 1", "뒷발 → 골반 → 어깨 → 오른팔 순서로 풀린다", "카메라가 주먹을 따라 함께 들어간다"),
        (2.21, "4  표정", "10분의 1", "놀람 → 이를 악묾", "주먹이 오른쪽에서 일직선으로 들어온다"),
        (2.86, "5  타격", "약 20분의 1", "번개가 치고, 곧게 뻗은 오른팔에 볼이 뭉개진다", "카메라가 얼굴이 화면을 채울 때까지 다가간다"),
        (3.86, "6  고개가 돌아간다", "약 10분의 1", "얼굴이 주먹에서 떨어져 나간다", "카메라는 버티며 지켜본다"),
        (4.34, "7  마무리", "다시 제 속도", "정장 입은 사람이 도로에 쓰러진다", "카메라가 충격에 튕겨 나온다")]
for f in range(1 + k, 121, n):
    t = (f - 1) / 24
    im = Image.new("RGB", (1920, 720), (14, 15, 18))
    im.paste(Image.open(O + "/frames/%04d.png" % f).convert("RGB").resize((1280, 720), Image.LANCZOS), (0, 0))
    im.paste(Image.open(O + "/outside/%04d.png" % f).convert("RGB").resize((632, 395), Image.LANCZOS), (1288, 0))
    d = ImageDraw.Draw(im)
    i = max(j for j, s in enumerate(STEP) if t >= s[0] - 1e-6)
    s = STEP[i]
    d.text((1306, 10), "밖에서 본 촬영 모습", font=F(20), fill=(170, 174, 182))
    d.text((1306, 412), s[1], font=F(36, True), fill=(255, 196, 70))
    d.text((1306, 470), s[3], font=F(24), fill=(236, 238, 242))
    d.text((1306, 504), s[4], font=F(24), fill=(236, 238, 242))
    d.text((1306, 556), "시간 빠르기", font=F(20), fill=(150, 154, 162)); d.text((1430, 552), s[2], font=F(24, True), fill=(236, 238, 242))
    d.text((1306, 592), "렌즈", font=F(20), fill=(150, 154, 162)); d.text((1430, 588), "%.0f mm" % sh.camera(t)["lens"], font=F(24, True), fill=(236, 238, 242))
    x0, x1, y = 1306, 1900, 660
    B = [q[0] for q in STEP] + [5.0]
    for j in range(len(STEP)):
        a, b = x0 + (x1 - x0) * B[j] / 5, x0 + (x1 - x0) * B[j + 1] / 5
        d.rectangle((a + 1, y, b - 2, y + 14), fill=(255, 196, 70) if j == i else (66, 70, 78))
    p = x0 + (x1 - x0) * t / 5
    d.rectangle((p - 2, y - 7, p + 2, y + 21), fill=(255, 255, 255))
    d.text((x0, y + 24), "%.1f초 / 5초" % t, font=F(18), fill=(170, 174, 182))
    im.save(O + "/explain/%04d.png" % f, compress_level=1)
