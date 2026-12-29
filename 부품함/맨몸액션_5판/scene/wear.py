# -*- coding: utf-8 -*-
"""옷. 맞는 사람 = 정장, 때리는 사람 = 긴 코트. 모델은 블록아웃의 윤곽을 그대로 그리므로 옷의 부피가 있어야 한다.
코트 자락은 이야기 시각으로 흔들리게 계산한다(느린 구간에서는 천이 떠 있는 듯 천천히 움직인다). 바깥 파이썬으로 돌린다"""
import time

import numpy as np

import common as cm
import moves as mv
from parts import cut, weights
from sdf import cap, ell, side, smax, smin

S, D = np.array([-0.005, 0.195, 1.445]), np.array([0, 0.70711, -0.70711])
E, W = S + D * 0.30, S + D * 0.57


def sleeves(Q, a, b, c):
    """소매. 끝은 팔에 똑바로 잘라 손목이 말끔하게 나오게 한다"""
    return smax(smin(cap(Q, S, E, a, b), cap(Q, E, W + D * 0.05, b, c), 0.02), (Q - (W - D * 0.012)) @ D, 0.004)


def torso(P, Q, f, hem):
    d = ell(P, (0.004, 0, 1.325), (0.130 * f, 0.186 * f, 0.205))
    d = smin(d, cap(Q, (-0.014, 0.05, 1.468), (-0.006, 0.200, 1.452), 0.060, 0.064), 0.05)                # 어깨
    d = smin(d, ell(P, (0.008, 0, 1.10), (0.118 * f, 0.150 * f, 0.22)), 0.06)
    d = smin(d, ell(P, (0.0, 0, 0.92), (0.136 * f, 0.178 * f, 0.19)), 0.06)
    d = smax(d, hem - P[:, 2], 0.004)
    hole = cap(P, (-0.012, 0, 1.47), (0.004, 0, 1.75), 0.083, 0.090)
    return smax(d, -hole, 0.006)


def legs(Q, a, b, c):
    d = cap(Q, (0, 0.098, 0.95), (0, 0.10, 0.51), a, b)
    d = smin(d, cap(Q, (0, 0.10, 0.51), (0, 0.10, 0.115), b, c), 0.03)
    d = smin(d, ell(Q, (-0.01, 0.03, 0.95), (0.118, 0.13, 0.10)), 0.04)
    foot = smin(cap(Q, (-0.055, 0.10, 0.046), (0.060, 0.102, 0.052), 0.047, 0.047), cap(Q, (0.055, 0.103, 0.040), (0.180, 0.110, 0.026), 0.046, 0.036), 0.03)
    return smin(np.maximum(d, 0.075 - Q[:, 2]), np.maximum(foot, -Q[:, 2]), 0.008)


def suit(P):
    Q = side(P)
    d = smin(torso(P, Q, 1.07, 0.83), sleeves(Q, 0.077, 0.060, 0.043), 0.035)
    v = np.maximum(Q[:, 1] - 0.074 * np.clip((P[:, 2] - 1.235) / 0.255, 0, 1), np.maximum(1.235 - P[:, 2], 0.03 - P[:, 0]))      # 앞섶의 V
    return np.minimum(smax(d, -v, 0.004), legs(Q, 0.104, 0.080, 0.066))


def shirt(P):
    Q = side(P)
    return smax(torso(P, Q, 0.985, 1.12), P[:, 2] - 1.488, 0.003)


def tie():
    """셔츠 앞면을 따라 내려오는 넥타이"""
    z = np.linspace(1.492, 1.20, 26)
    w = np.interp(z, [1.20, 1.30, 1.452, 1.456, 1.492], [0.036, 0.030, 0.0135, 0.0205, 0.0165])
    V = []
    for q in (0.0045, -0.004):
        for zz, ww in zip(z, w):
            for y in np.linspace(-ww, ww, 5):
                x = np.linspace(0.0, 0.24, 481)
                d = shirt(np.stack([x, np.full(481, y), np.full(481, min(zz, 1.476))], 1))
                i = np.where(d < 0)[0]
                V.append((x[i[-1]] + q + 0.010 * np.clip((zz - 1.440) / 0.02, 0, 1) + 0.003 * (1 - (y / ww) ** 2), y, zz))
    F, n = [], 26 * 5
    for j in range(25):
        for i in range(4):
            a = j * 5 + i
            F += [(a, a + 5, a + 6, a + 1), (n + a, n + a + 1, n + a + 6, n + a + 5)]
        for e in (0, 4):
            a = j * 5 + e
            F.append((a, n + a, n + a + 5, a + 5) if e == 0 else (a, a + 5, n + a + 5, n + a))
    return np.array(V), np.array(F)


def coat(P):
    Q = side(P)
    d = smin(torso(P, Q, 1.10, 0.99), sleeves(Q, 0.080, 0.064, 0.050), 0.035)
    collar = np.maximum(np.abs(np.hypot((P[:, 0] + 0.016) / 1.02, P[:, 1]) - 0.098 - 0.10 * (P[:, 2] - 1.50)) - 0.007, np.maximum(1.47 - P[:, 2], P[:, 2] - 1.585 + 0.20 * P[:, 0]))
    return np.minimum(np.minimum(d, collar), legs(Q, 0.098, 0.072, 0.060))


# ── 코트 자락 ──
NU, NVV, GAP = 60, 20, np.radians(13)
_th = np.linspace(GAP, 2 * np.pi - GAP, NU)
_v = np.linspace(0, 1, NVV)
_z = 1.09 - _v * 0.74
_rx, _ry = 0.146 + 0.150 * _v ** 0.9, 0.184 + 0.140 * _v ** 0.9
REST = np.stack([_rx[:, None] * np.cos(_th), _ry[:, None] * np.sin(_th), np.repeat(_z[:, None], NU, 1)], axis=-1)      # (세로, 둘레, 3)
QUADS = np.array([(j * NU + i, j * NU + i + 1, (j + 1) * NU + i + 1, (j + 1) * NU + i) for j in range(NVV - 1) for i in range(NU - 1)])
PIN = 3


def skirt(dt=0.002, iters=9):
    k = mv.SCALE["A"]
    R = REST.reshape(-1, 3) * k
    ws = np.array([float(cm.story(i / cm.FPS)) for i in range(cm.N)])
    from parts import BONES
    J = {}
    for b in ("pelvis", "spine", "chest", "neck", "head"):
        J[b] = np.array(mv.J[b], float) * k
    WT = weights(REST.reshape(-1, 3) * (1, 0.35, 1))[:, [BONES.index("pelvis"), BONES.index("spine")]]
    WT = np.where(WT.sum(1, keepdims=True) > 1e-6, WT, np.array([1.0, 0.0]))
    WT = WT / WT.sum(1, keepdims=True)

    def pinned(w):
        B = mv.trunk("A", w)
        out = 0
        for i, b in enumerate(("pelvis", "spine")):
            out = out + WT[:, i:i + 1] * ((R - J[b]) @ B[b][:3, :3].T + B[b][:3, 3])
        return out

    X = pinned(ws[0])
    V = np.zeros_like(X)
    G = R.reshape(NVV, NU, 3)
    free = np.ones((NVV, NU)); free[:PIN] = 0
    F = free.reshape(-1, 1)
    pairs = []
    idx = np.arange(NVV * NU).reshape(NVV, NU)
    for a, b, s in ((idx[:-1], idx[1:], 1.0), (idx[:, :-1], idx[:, 1:], 1.0), (idx[:-1, :-1], idx[1:, 1:], 0.6), (idx[:-1, 1:], idx[1:, :-1], 0.6), (idx[:-2], idx[2:], 0.12), (idx[:, :-2], idx[:, 2:], 0.12)):
        for q in (0, 1):                                           # 서로 겹치지 않는 두 무리로 나눠 한꺼번에 푼다
            if a.shape[0] == NVV - 1 and a.shape[1] == NU or a.shape[0] == NVV - 2:
                A_, B_ = a[q::2].ravel(), b[q::2].ravel()
            else:
                A_, B_ = a[:, q::2].ravel(), b[:, q::2].ravel()
            pairs.append((A_, B_, np.linalg.norm(R[A_] - R[B_], axis=1), s))
    lag, t, out = 0.35, ws[0] - 0.35, {}
    left = list(range(cm.N))
    t0 = time.time()
    while left:
        t += dt
        w = max(t, ws[0])
        P = X + dt * V * (1 - 1.9 * dt) + np.array([0, 0, -9.8]) * dt * dt
        T = pinned(w)
        P = P * F + T * (1 - F)
        B = mv.body("A", w)
        C = []
        for s in "LR":
            h, kn, an = (B[b + s][:3, 3] for b in ("thigh_", "shin_", "foot_"))
            C += [(h, kn, 0.112, 0.086), (kn, an, 0.084, 0.070)]
        C.append((B["pelvis"][:3, 3] + (0, 0, 0.04), B["pelvis"][:3, 3] - (0, 0, 0.06), 0.150, 0.150))
        for _ in range(iters):
            for a, b, L, st in pairs:
                d = P[b] - P[a]
                n = np.linalg.norm(d, axis=1)
                wa, wb = F[a, 0], F[b, 0]
                c = st * (n - L) / np.maximum(n, 1e-9) / np.maximum(wa + wb, 1e-9)
                P[a] += (c * wa)[:, None] * d
                P[b] -= (c * wb)[:, None] * d
        for a, b, ra, rb in C:
            v = b - a
            h = np.clip((P - a) @ v / (v @ v), 0, 1)
            q = P - a - h[:, None] * v
            n = np.linalg.norm(q, axis=1)
            r = ra + (rb - ra) * h
            hit = (n < r) & (F[:, 0] > 0)
            P[hit] += (q[hit] / np.maximum(n[hit], 1e-9)[:, None]) * (r - n)[hit][:, None]
        P[:, 2] = np.maximum(P[:, 2], 0.015)
        V = np.clip((P - X) / dt, -9, 9)
        X = P
        while left and ws[left[0]] <= t + 1e-9:
            out[left[0]] = X.copy()
            left.pop(0)
    print("코트 자락 %.1f초" % (time.time() - t0))
    return np.array([out[i] for i in range(cm.N)], np.float32)


if __name__ == "__main__":
    out = {}
    for who, f in (("A", coat), ("B", suit)):
        V, F = cut(f, (-0.20, -0.72, -0.02), (0.25, 0.72, 1.63), 0.0095)
        out.update({who + "_V": V, who + "_F": F, who + "_W": weights(V)})
        print(who, "옷", len(V))
    V, F = cut(shirt, (-0.18, -0.26, 1.08), (0.20, 0.26, 1.56), 0.008)
    out.update(shirt_V=V, shirt_F=F, shirt_W=weights(V * (1, 0.2, 1)))
    V, F = tie()
    out.update(tie_V=V, tie_F=F, tie_W=weights(V * (1, 0.2, 1)))
    out.update(skirt=skirt(), skirt_F=QUADS)
    np.savez_compressed("../out/wear.npz", **out)
