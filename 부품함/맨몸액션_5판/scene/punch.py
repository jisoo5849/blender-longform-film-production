# 결정타를 숫자로 본다: 주먹·어깨의 빠르기, 팔 굽힘, 골반 자리
import sys; sys.path.insert(0, ".")
import numpy as np, moves as mv
np.set_printoptions(precision=3, suppress=True)
K, C, d, L, q, go = mv.line()
print("당긴 주먹", K, "닿는 곳", C, "방향 %.1f도, 오르막 %.1f도" % (np.degrees(np.arctan2(d[1], d[0])), np.degrees(np.arcsin(d[2]))), "길이 %.2f m" % L)
def st(w):
    b = mv.body("A", w); M = b["hand_" + mv.HS]; return M[:3, 3] + M[:3, :3] @ mv.FRONT, b["uarm_" + mv.HS][:3, 3], b["farm_" + mv.HS][:3, 3], M[:3, 3], b["pelvis"][:3, 3], b
e = 0.002
for w in [float(x) for x in np.r_[np.arange(-0.60, -0.30, 0.05), np.arange(-0.30, 0.001, 0.02), 0.01, 0.03, 0.047, 0.06, 0.08, 0.10, 0.12, 0.16, 0.22, 0.32, 0.5]]:
    a, c = st(w - e), st(w + e); t, S, E, W, P, b = st(w)
    v = [np.linalg.norm(c[i] - a[i]) / (2 * e) for i in range(5)]
    u, f = E - S, W - E
    leg = {s: np.linalg.norm(b["foot_" + s][:3, 3] - (b["pelvis"][:3, :3] @ (np.array([0, (0.1 if s == "L" else -0.1), -0.04]) * 0.985) + P)) for s in "LR"}
    slip = {s: np.linalg.norm((b["foot_" + s] @ np.r_[mv.BALL * 0.985, 1])[:3] - np.array([*mv.T["A"]["foot_" + s](w)[:2], mv.T["A"]["foot_" + s](w)[2] + 0.015])) for s in "LR"}
    off = np.linalg.norm((t - K) - ((t - K) @ d) * d) if mv.LAUNCH <= w <= 0 else float("nan")
    print("%+.3f 주먹 %5.1f 어깨 %4.1f 골반 %4.1f m/s | 굽힘 %3.0f 어깨~손목 %.2f | 줄에서 %2.0f mm | 골반 %s | 다리 L %.2f R %.2f 발 뜸 %.0f %.0f mm" % (w, v[0], v[1], v[4], np.degrees(np.arccos(np.clip(u @ f / np.linalg.norm(u) / np.linalg.norm(f), -1, 1))), np.linalg.norm(W - S), off * 1000, np.round(P, 2), leg["L"], leg["R"], slip["L"] * 1000, slip["R"] * 1000))
print("골반을 더 민 값", [round(float(mv.lunge(w) @ mv.LEANTO), 3) for w in (0, 0.02, 0.047, 0.08, 0.1)])
