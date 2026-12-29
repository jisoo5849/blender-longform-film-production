# -*- coding: utf-8 -*-
"""숫자로 보는 검사: 뚫림, 바닥, 미끄러짐, 튐, 화면 안"""
import numpy as np
import common as cm, face as fc, moves as mv, shot as sh
from sdf import fist as _fist, body


def fist(q):
    """맞히는 손(mv.HS)의 모양. 본은 왼손이라 오른손이면 좌우를 뒤집어 잰다"""
    return _fist(q * np.array([1.0, mv.SG, 1.0]))
from scipy.spatial import cKDTree
T = np.arange(cm.N) / cm.FPS; W = [float(cm.story(t)) for t in T]
P = np.load("../out/acting.npz")["P"]; parts = np.load("../out/parts.npz")
FV = parts["fist_V"]; kB, kA = mv.SCALE["B"], mv.SCALE["A"]
# 1) 주먹이 얼굴을 뚫는가(얼굴 살갗 점이 주먹 속에 들어간 깊이)
bad = []
for i in range(66, 112):
    H, G = mv.headc("B", W[i]), mv.body("A", W[i])["hand_" + mv.HS]
    X = (P[i][:fc.NV] * kB) @ H[:3, :3].T + H[:3, 3]
    q = (X - G[:3, 3]) @ G[:3, :3] / kA
    near = np.linalg.norm(q - (0.05, 0, 0), axis=1) < 0.12
    d = fist(q[near]) * 1000 if near.any() else np.array([9.0])
    bad.append((i + 1, round(float(d.min()), 1), int((d < -1.5).sum())))
print("주먹 속 얼굴 점(장, 깊이 mm, 점 수):", [b for b in bad if b[2] > 0] or "없음")
# 2) 발: 바닥 아래로, 딛고 있는데 미끄러짐
for who in "AB":
    low, slip = 0, []
    prev = {}
    for i in range(cm.N):
        b = mv.body(who, W[i])
        for s in "LR":
            M = b["foot_" + s]; ball = M[:3, :3] @ (mv.BALL * mv.SCALE[who]) + M[:3, 3]
            want = mv.T[who]["foot_" + s](W[i])
            if s in prev and want[2] < 0.002 and prev[s][1] < 0.002: slip.append((np.linalg.norm(ball[:2] - prev[s][0][:2]) * 1000, i + 1, s))
            low = min(low, ball[2] - 0.015); prev[s] = (ball, want[2])
    slip.sort(reverse=True); print(who, "발이 바닥 아래 %.0f mm" % (-low * 1000), "딛은 발의 미끄러짐(mm, 장):", [(round(a), f, s) for a, f, s in slip[:4]])
# 3) 관절이 한 장 만에 튀는 곳(이야기 시각으로 나눈 빠르기)
for who in "AB":
    B = [mv.body(who, w) for w in W]; out = []
    for k in B[0]:
        p = np.array([b[k][:3, 3] for b in B]); v = np.linalg.norm(np.diff(p, axis=0), axis=1) / np.maximum(np.diff(W), 1e-4)
        R = [np.degrees(np.arccos(np.clip((np.trace(B[i][k][:3, :3].T @ B[i + 1][k][:3, :3]) - 1) / 2, -1, 1))) for i in range(cm.N - 1)]
        out += [(round(float(v.max()), 1), k, int(v.argmax()) + 1), ]
        if max(R) > 75: print("  한 장에 크게 돈 뼈:", who, k, "%.0f도" % max(R), "장", int(np.argmax(R)) + 1)
    out.sort(reverse=True); print(who, "가장 빠른 곳(m/s):", out[:4])
# 4) 두 몸이 겹치는가(뼈 사이 거리)
seg = [("pelvis", "chest"), ("uarm_L", "farm_L"), ("farm_L", "hand_L"), ("uarm_R", "farm_R"), ("farm_R", "hand_R"), ("thigh_L", "shin_L"), ("shin_L", "foot_L"), ("thigh_R", "shin_R"), ("shin_R", "foot_R"), ("neck", "head")]
rad = dict(pelvis=0.14, uarm=0.05, farm=0.04, thigh=0.07, shin=0.045, neck=0.06)
worst = []
for i, w in enumerate(W):
    a, b = mv.body("A", w), mv.body("B", w)
    pa, pb = [], []
    for m, L in ((a, pa), (b, pb)):
        for x, y in seg:
            L.append((x, rad[x.split("_")[0]], m[x][:3, 3] + np.linspace(0, 1, 9)[:, None] * (m[y][:3, 3] - m[x][:3, 3])))
    for n1, r1, x in pa:
        for n2, r2, y in pb:
            d = np.linalg.norm(x[:, None] - y[None], axis=2).min() - r1 - r2
            if d < -0.02: worst.append((round(d * 1000), i + 1, n1, n2))
worst.sort(); print("두 몸이 겹친 곳(mm, 장, A, B):", worst[:8] or "없음", "모두", len(worst))
# 5) 화면 안: 얼굴 자리와 크기
for f in (1, 24, 40, 46, 60, 74, 84, 98, 102, 104, 108, 114, 120):
    c = sh.camera(T[f - 1]); R = sh.matrix(c); H = mv.headc("B", W[f - 1])
    def scr(p):
        q = R.T @ (p - c["eye"]); s = c["lens"] / 36 / -q[2]; return 0.5 + q[0] * s, 0.5 - q[1] * s * 16 / 9
    t, b_ = scr(H[:3, 3] + H[:3, 2] * 0.12), scr(H[:3, 3] - H[:3, 2] * 0.12)
    print("장 %3d 얼굴 (%.2f, %.2f) 크기 %.0f%%" % (f, (t[0] + b_[0]) / 2, (t[1] + b_[1]) / 2, abs(b_[1] - t[1]) * 100), end=" | ")
print()
