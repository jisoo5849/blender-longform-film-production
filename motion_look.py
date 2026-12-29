# -*- coding: utf-8 -*-
"""동작 파일(fbx·bvh)이 어떤 움직임인지 회색 대역으로 그려 본다. 웹앱의 동작 노드에 보이는 미리보기와, 기준 이미지에 넘기는 자세 그림.
  blender -b --factory-startup -P motion_look.py -- <작품의 tools 폴더> <동작 파일> <결과 이름(확장자 없이)> [초]
→ <이름>.mp4 (움직임) · <이름>.png (그 초의 자세. 안 적으면 팔다리를 가장 크게 뻗은 순간)"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

tools, src, out, *when = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, tools)
sys.dont_write_bytecode = True
import stage as st  # noqa: E402

root = tempfile.mkdtemp(prefix="motion_look_")
st.ROOT, st.GUIDE = root, os.path.join(root, "out", "guide")
m = st._motion(os.path.abspath(src))
P, long = m["spots"], (len(m["spots"]) - 1) / m["fps"]
sec = max(1, min(12, math.ceil(long)))
go = {q: max((p["hand" + q] - P[0]["hand" + q]).length for p in P) for q in "LR"}
near = -1 if go["R"] >= go["L"] else 1                              # 더 많이 움직이는 팔 쪽에서 본다
k = 1.0 / (sum((p["legL"] - p["shinL"]).length + (p["shinL"] - p["footL"]).length for p in P[:1]) / 0.79)      # 사람 키 1.7 m 로 맞춘 비율
mid = lambda p: (p["legL"] + p["legR"]) * 0.5 * k  # noqa: E731
xs, ys = [[(mid(p) - mid(P[0]))[i] for p in P] for i in (0, 1)]
cx, cy, wide = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(max(xs) - min(xs), max(ys) - min(ys))
a, d = math.radians(42 * near), 3.9 + wide * 1.1
os.makedirs(os.path.join(root, "scene"))
json.dump({"name": "look", "width": 480, "height": 480, "fps": 24, "cast": {"a": {"word": "person", "he": "they", "height": 1.7, "body": "adult", "sex": "m", "look": ""}},
           "shots": [{"id": "s01", "sec": sec, "cast": ["a"], "camera": {"eye": [cx + math.sin(a) * d, cy - math.cos(a) * d, 1.35], "look": [cx, cy, 0.88], "lens": 50}}]}, open(os.path.join(root, "scene", "shots.json"), "w", encoding="utf-8"))
open(os.path.join(root, "scene", "scene.py"), "w", encoding="utf-8").write(
    "import stage as st\ndef build():\n    st.box('floor', (0, 0, -0.05), (60, 60, 0.1), back=True)\n    st.person('a', 0, 0, 0)\n    st.mocap('a', %r, 's01', at=(0, 0), yaw=0)\n" % os.path.abspath(src).replace("\\", "/"))
st.build(save=False)
sc, d = st._scene(), os.path.join(root, "f")
os.makedirs(d)
last = min(sec * 24, round(long * 24))
sc.render.resolution_x = sc.render.resolution_y = 320
n = 0
for f in range(1, last + 2, 2):
    st._show(sc, f)
    st._render(os.path.join(d, "%04d.png" % n), grey=True)
    n += 1
reach = lambda p: max((p["hand" + q] - p["arm" + q]).length for q in "LR") + 0.7 * max((p["foot" + q] - p["leg" + q]).length for q in "LR") + 0.5 * (p["footL"] - p["footR"]).length  # noqa: E731
best = min(len(P) - 1, round(float(when[0]) * m["fps"])) if when else max(range(len(P)), key=lambda i: reach(P[i]))
sc.render.resolution_x = sc.render.resolution_y = 768
for g in (g for g in sc.objects if g.get("tone") == "line"):
    g.hide_render = True
st._show(sc, 1 + min(last, round(best / m["fps"] * 24)))
st._render(os.path.join(root, "pose.png"), grey=True)
os.makedirs(os.path.dirname(out), exist_ok=True)
shutil.copyfile(os.path.join(root, "pose.png"), out + ".png")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "12", "-i", os.path.join(d, "%04d.png"), "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", out + ".mp4"], check=True)
shutil.rmtree(root, ignore_errors=True)
print("@@" + json.dumps({"sec": round(long, 1), "at": round(best / m["fps"], 2)}))
