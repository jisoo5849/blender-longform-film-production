# -*- coding: utf-8 -*-
"""모양을 식으로 빚는 데 쓰는 것들(거리장). P = (n, 3)"""
import numpy as np


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k): return -smin(-a, -b, k)


def ell(P, c, r):
    r = np.asarray(r, float)
    Q = P - np.asarray(c, float)
    a, b = np.linalg.norm(Q / r, axis=1), np.linalg.norm(Q / (r * r), axis=1)
    return a * (a - 1) / np.maximum(b, 1e-9)


def cap(P, a, b, ra, rb=None):
    a, b = np.asarray(a, float), np.asarray(b, float)
    v = b - a
    h = np.clip((P - a) @ v / (v @ v), 0, 1)
    return np.linalg.norm(P - a - h[:, None] * v, axis=1) - (ra + ((ra if rb is None else rb) - ra) * h)


def rbox(P, c, half, r, R=None):
    Q = P - np.asarray(c, float)
    if R is not None:
        Q = Q @ R
    q = np.abs(Q) - (np.asarray(half, float) - r)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r


def side(P):
    Q = P.copy()
    Q[:, 1] = np.abs(Q[:, 1])
    return Q


# ── 주먹 ── 왼손, 손등이 위(+Z), 앞(+X)으로 겨눈다. 원점은 손목, 엄지는 -Y 쪽
FINGERS = [(-0.0315, 0.000, 0.0118), (-0.0105, 0.003, 0.0122), (0.0100, 0.001, 0.0116), (0.0290, -0.005, 0.0104)]


def fist(P, k=0.0045):
    d = rbox(P, (0.047, 0, 0.004), (0.043, 0.038, 0.0165), 0.0135)                                   # 손등
    d = smin(d, cap(P, (-0.045, 0, 0.0), (0.018, 0, 0.001), 0.0265, 0.0285), 0.016)                   # 손목
    for y, x, r in FINGERS:
        f = cap(P, (0.086 + x, y, 0.010), (0.0905 + x, y, -0.026), r, r * 0.95)                       # 첫 마디(주먹 앞면)
        f = smin(f, cap(P, (0.0905 + x, y, -0.026), (0.060 + x, y, -0.034), r * 0.95, r * 0.88), 0.003)
        f = smin(f, cap(P, (0.060 + x, y, -0.034), (0.052 + x, y, -0.016), r * 0.88, r * 0.8), 0.003)
        d = smin(d, f, k)
    d = smin(d, rbox(P, (0.056, -0.004, -0.017), (0.030, 0.034, 0.020), 0.012), 0.006)                # 손바닥 안쪽(손가락 사이 빈틈을 메운다)
    d = smin(d, ell(P, (0.066, -0.033, -0.022), (0.022, 0.012, 0.015)), 0.006)
    t = cap(P, (0.018, -0.026, -0.008), (0.046, -0.047, -0.016), 0.0165, 0.0135)
    t = smin(t, cap(P, (0.046, -0.047, -0.016), (0.078, -0.040, -0.034), 0.0135, 0.0118), 0.006)
    t = smin(t, cap(P, (0.078, -0.040, -0.034), (0.089, -0.013, -0.045), 0.0118, 0.0100), 0.005)
    return smin(d, t, 0.005)


def grad(f, P, e=4e-4):
    g = np.stack([f(P + np.eye(3)[i] * e) - f(P - np.eye(3)[i] * e) for i in range(3)], axis=1)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


# ── 몸 ── 쉴 때 자세(팔은 45도로 벌림), 키 1.80 m. 머리와 주먹은 따로
def body(P, bulk=1.0):
    Q, b = side(P), bulk
    d = ell(P, (0.004, 0, 1.335), (0.118 * b, 0.172 * b, 0.185))                                      # 가슴통
    d = smin(d, ell(Q, (0.068, 0.078, 1.372), (0.052 * b, 0.082 * b, 0.056)), 0.035)                   # 가슴 근육
    d = smin(d, ell(Q, (-0.055, 0.095, 1.36), (0.055 * b, 0.075 * b, 0.12)), 0.04)                     # 등
    d = smin(d, ell(P, (0.008, 0, 1.13), (0.098 * b, 0.134 * b, 0.16)), 0.05)                          # 배
    d = smin(d, ell(P, (-0.004, 0, 0.975), (0.108 * b, 0.158 * b, 0.105)), 0.05)                       # 골반
    d = smin(d, ell(Q, (-0.055, 0.072, 0.925), (0.078, 0.084, 0.085)), 0.035)                          # 엉덩이
    d = smin(d, cap(P, (-0.018, 0, 1.46), (-0.002, 0, 1.64), 0.069 * b, 0.057 * b), 0.035)             # 목
    d = smin(d, cap(Q, (-0.022, 0.035, 1.53), (-0.010, 0.165, 1.468), 0.036 * b, 0.040 * b), 0.04)     # 어깨 위 근육
    S, a = np.array([-0.005, 0.195, 1.445]), np.array([0, 0.70711, -0.70711])
    E, W = S + a * 0.30, S + a * 0.57
    arm = cap(Q, S, E, 0.056 * b, 0.040 * b)
    arm = smin(arm, ell(Q, S + np.array([0.0, 0.006, 0.002]), (0.066 * b, 0.066 * b, 0.066 * b)), 0.03)
    arm = smin(arm, cap(Q, S + a * 0.10 + (0.016, 0, 0), S + a * 0.20 + (0.014, 0, 0), 0.040 * b, 0.036 * b), 0.02)
    arm = smin(arm, cap(Q, S + a * 0.09 + (-0.016, 0, 0), S + a * 0.22 + (-0.012, 0, 0), 0.040 * b, 0.034 * b), 0.02)
    arm = smin(arm, cap(Q, E, W, 0.0415 * b, 0.0275), 0.02)
    arm = smin(arm, cap(Q, E + a * 0.05, E + a * 0.11, 0.046 * b, 0.040 * b), 0.025)
    d = smin(d, arm, 0.030)
    H, K, A = np.array([0, 0.098, 0.94]), np.array([0, 0.10, 0.51]), np.array([0, 0.10, 0.09])
    leg = cap(Q, H, K, 0.092 * b, 0.057)
    leg = smin(leg, cap(Q, (0.026, 0.104, 0.80), (0.022, 0.104, 0.62), 0.066 * b, 0.050), 0.03)
    leg = smin(leg, cap(Q, K, A, 0.055, 0.037), 0.03)
    leg = smin(leg, cap(Q, (-0.022, 0.10, 0.42), (-0.016, 0.10, 0.28), 0.048, 0.036), 0.03)
    d = smin(d, leg, 0.035)
    foot = smin(cap(Q, (-0.052, 0.10, 0.042), (0.060, 0.102, 0.050), 0.043, 0.044), cap(Q, (0.055, 0.103, 0.038), (0.168, 0.110, 0.022), 0.043, 0.036), 0.03)
    foot = np.maximum(foot, -Q[:, 2])                                                                 # 바닥은 평평하게
    return smin(d, foot, 0.025)
