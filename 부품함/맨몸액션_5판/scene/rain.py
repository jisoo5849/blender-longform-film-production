# -*- coding: utf-8 -*-
"""비. 모두 같은 빠르기로 떨어지므로 한 덩어리로 만들어 통째로 내린다. 이야기 시각으로 떨어져서 슬로모션에서는 방울이 떠 있다"""
import numpy as np

import bl
import common as cm
import moves as mv

FALL = np.array([0.55, 0.0, -8.2])                               # 떨어지는 빠르기(m/s, 바람에 조금 기운다)


def _shape(n=5):
    """길쭉한 방울(위아래 꼭짓점 + 고리)"""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = np.concatenate([[(0, 0, 1)], np.stack([np.cos(a), np.sin(a), 0 * a - 0.25], 1), [(0, 0, -1)]])
    F = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)] + [(n + 1, 1 + (i + 1) % n, 1 + i) for i in range(n)]
    return V, np.array(F)


def make(B, seed=11):
    rs = np.random.RandomState(seed)
    w0, w1 = B.WS[0], B.WS[-1]
    V0, F0 = _shape()
    d = -FALL / np.linalg.norm(FALL)                             # 방울의 긴 쪽 = 떨어지는 쪽
    R = np.stack([np.cross((0, 1, 0), d) / np.linalg.norm(np.cross((0, 1, 0), d)), (0, 1, 0), d], axis=1)
    H = mv.headc("B", 0.0)[:3, 3]
    P, S = [], []
    n = 15000                                                    # 넓은 곳의 비: 가늘고 길다
    top, bottom = 4.6 - FALL[2] * (w1 - 0) * 1.0, 0.0 + FALL[2] * (0 - w0) * 1.0
    p = np.stack([rs.uniform(-5.0, 5.0, n), rs.uniform(-4.4, 6.0, n), rs.uniform(bottom, top, n)], 1)
    P.append(p); S.append(np.stack([np.full(n, 0.0011), rs.uniform(0.020, 0.045, n)], 1))
    s0, s1 = -0.16, 0.10                                         # 슬로모션 때 얼굴 둘레를 지나는 비: 굵고 짧은 방울
    n = 8600
    p = np.stack([H[0] + rs.uniform(-1.3, 1.7, n), H[1] + rs.uniform(-0.9, 1.9, n), rs.uniform(H[2] - 1.0 + FALL[2] * -s0 * 1.0, H[2] + 1.0 - FALL[2] * s1, n)], 1)
    r = np.minimum(rs.gamma(3.0, 0.00026, n) + 0.0005, 0.0019)
    P.append(p); S.append(np.stack([r, r * rs.uniform(2.0, 4.2, n)], 1))
    P, S = np.concatenate(P), np.concatenate(S)
    keep = np.ones(len(P), bool)                                 # 렌즈 바로 앞을 지나는 방울은 뺀다
    for t in np.linspace(1.5, 4.5, 40):
        import shot as sh
        q = P + FALL * float(cm.story(t)) - sh.camera(t)["eye"]
        keep &= np.linalg.norm(q, axis=1) > 0.30
    for w in np.linspace(-0.15, 0.10, 26):                       # 몸속을 지나는 방울도 뺀다
        Hb = mv.headc("B", w)[:3, 3]
        q = P + FALL * w - Hb
        keep &= ~((np.linalg.norm(q[:, :2], axis=1) < 0.125) & (q[:, 2] < 0.13) & (q[:, 2] > -0.4))
    P, S = P[keep], S[keep]
    m = len(P)
    V = (V0[None] * np.stack([S[:, 0], S[:, 0], S[:, 1]], 1)[:, None]).reshape(-1, 3) @ R.T + np.repeat(P, len(V0), 0)
    F = (F0[None] + (np.arange(m) * len(V0))[:, None, None]).reshape(-1, 3)
    o = B.solid("비", V, F, 0.75, "비", True, bl.clay("rain", 0.12, 0.7))
    B.keys(o, "location", np.array([B.flip(FALL * w) for w in B.WS]))
    print("빗방울", m)
    return o
