# 왼팔의 움직임을 한 장씩 잰다: 굽힘, 손과 어깨 사이, 한 장에 돈 각도, 빠르기
import sys; sys.path.insert(0, ".")
import numpy as np, common as cm, moves as mv
W = [float(cm.story(i / 24)) for i in range(120)]; B = [mv.body("A", w) for w in W]
rot = lambda k, i: np.degrees(np.arccos(np.clip((np.trace(B[i][k][:3, :3].T @ B[i + 1][k][:3, :3]) - 1) / 2, -1, 1)))
lo, hi = (int(x) for x in sys.argv[1:3]) if len(sys.argv) > 2 else (20, 44)
for i in range(lo - 1, hi):
    b = B[i]; S, E, H = b["uarm_L"][:3, 3], b["farm_L"][:3, 3], b["hand_L"][:3, 3]
    u, f = E - S, H - E
    print("%3d w %+.3f 굽힘 %3.0f 어깨~손 %.2f m | 한 장에 돈 각도 위팔 %3.0f 아래팔 %3.0f 손 %3.0f" % (i + 1, W[i], np.degrees(np.arccos(np.clip(u @ f / np.linalg.norm(u) / np.linalg.norm(f), -1, 1))), np.linalg.norm(H - S), rot("uarm_L", i), rot("farm_L", i), rot("hand_L", i)))
for k in ("uarm_L", "farm_L", "hand_L", "uarm_R", "farm_R", "hand_R"):
    R = np.array([rot(k, i) for i in range(119)]); print(k, "가장 많이 돈 장", [(int(i) + 1, round(float(R[i]))) for i in np.argsort(-R)[:4]])
F = np.array([mv.fist_L(w)[:3, 3] + mv.fist_L(w)[:3, :3] @ mv.FRONT for w in np.linspace(-0.2, 0, 81)])
a, b = F[0], F[-1]; d = (b - a) / np.linalg.norm(b - a); q = F - a; off = np.linalg.norm(q - (q @ d)[:, None] * d, axis=1)
print("주먹 길이 %.2f m, 곧은 줄에서 벗어난 최대 %.0f mm" % (np.linalg.norm(b - a), off.max() * 1000))
