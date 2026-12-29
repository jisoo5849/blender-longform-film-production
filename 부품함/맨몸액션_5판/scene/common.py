# -*- coding: utf-8 -*-
"""시간과 보간. t = 화면 시각(초), w = 이야기 시각(초, 주먹이 얼굴에 닿는 순간이 0). 블렌더와 바깥 파이썬이 함께 쓴다(numpy 만)."""
import numpy as np

FPS, N, LEN = 24, 120, 5.0
HIT = 2.86                                           # 화면에서 주먹이 닿는 시각


def ease(x, a=0.0, b=1.0):
    k = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return k * k * k * (k * (k * 6 - 15) + 10)


_PRE = [(0.0, 1.06), (0.60, 1.06), (0.84, 0.60), (1.02, 0.40), (1.40, 0.33), (1.80, 0.27), (2.05, 0.15), (2.35, 0.085), (2.70, 0.080), (2.88, 0.045)]


def rate(t):
    """시간이 흐르는 빠르기: 제 속도 → 0.33배(팔을 당겼다가 몸을 푸는 때) → 0.09배(다가오는 주먹) → 0.045배(눌리는 얼굴) → 0.11배(고개가 돌아감) → 제 속도"""
    t = np.asarray(t, float)
    x, y = np.array(_PRE).T
    i = np.clip(np.searchsorted(x, t, "right") - 1, 0, len(x) - 2)
    r = y[i] + (y[i + 1] - y[i]) * ease((t - x[i]) / (x[i + 1] - x[i]))
    return np.where(t < x[-1], r, 0.045) + 0.065 * ease(t, 3.78, 3.98) + 0.89 * ease(t, 4.32, 4.56)


_G = np.linspace(0, LEN + 0.25, 12601)
_R = rate((_G[1:] + _G[:-1]) / 2)
_W = np.concatenate([[0.0], np.cumsum(_R * np.diff(_G))])
_W -= np.interp(HIT, _G, _W)


def story(t):
    return np.interp(t, _G, _W)


def screen(w):
    return np.interp(w, _W, _G)


def flash(t):
    """번개의 밝기 0~1. 처음(와이드) · 팔을 뒤로 당긴 순간 · 주먹이 닿는 순간(느린 구간이라 오래 남는다) · 끝"""
    up = lambda a, r, d, k: np.where(np.asarray(t, float) < a, 0, k * np.clip((np.asarray(t, float) - a) / r, 0, 1) * np.exp(-np.clip(np.asarray(t, float) - a - r, 0, None) / d))  # noqa: E731
    return np.clip(up(0.16, 0.03, 0.05, 0.6) + up(0.27, 0.03, 0.09, 0.9) + up(1.14, 0.03, 0.05, 0.6) + up(1.25, 0.04, 0.22, 1.0) + up(HIT, 0.05, 0.42, 1.0) + up(3.52, 0.06, 0.30, 0.75) + up(4.60, 0.03, 0.05, 0.6) + up(4.70, 0.03, 0.13, 1.0), 0, 1)


class Track:
    """키 사이를 넘치지 않게 잇는 곡선(PCHIP). keys = [(시각, 값 또는 (값, …)), …]"""

    def __init__(self, keys, stop=True):
        self.T = np.array([k[0] for k in keys], float)
        self.V = np.array([np.atleast_1d(np.asarray(k[1], float)) for k in keys])
        self.one = np.ndim(keys[0][1]) == 0
        h = np.diff(self.T)[:, None]
        d = np.diff(self.V, axis=0) / h
        m = np.zeros_like(self.V)
        if len(self.T) > 2:
            a, b = d[:-1], d[1:]
            w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
            same = a * b > 0
            with np.errstate(divide="ignore", invalid="ignore"):
                m[1:-1] = np.where(same, (w1 + w2) / (w1 / a + w2 / b), 0)
        if not stop:
            m[0], m[-1] = d[0], d[-1]
        self.M = m

    def __call__(self, t):
        t = float(np.clip(t, self.T[0], self.T[-1]))
        i = int(np.clip(np.searchsorted(self.T, t, "right") - 1, 0, len(self.T) - 2))
        h = self.T[i + 1] - self.T[i]
        s = (t - self.T[i]) / h
        v = (1 + 2 * s) * (1 - s) ** 2 * self.V[i] + s * (1 - s) ** 2 * h * self.M[i] + s * s * (3 - 2 * s) * self.V[i + 1] + s * s * (s - 1) * h * self.M[i + 1]
        return float(v[0]) if self.one else v


def rx(a): c, s = np.cos(a), np.sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def ry(a): c, s = np.cos(a), np.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def rz(a): c, s = np.cos(a), np.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def ypr(v):
    """(왼쪽으로 돌기, 앞으로 숙이기, 오른쪽으로 기울기) 도 → 회전. 앞 +X, 왼쪽 +Y, 위 +Z"""
    y, p, r = np.radians(v)
    return rz(y) @ ry(p) @ rx(r)


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


def frame(axis, n):
    x = unit(axis)
    z = unit(np.asarray(n, float) - x * np.dot(n, x))
    return np.stack([x, np.cross(z, x), z], axis=1)


def half(A, B, k=0.5):
    """두 회전 사이(k)"""
    R = A.T @ B
    c = np.clip((np.trace(R) - 1) / 2, -1, 1)
    a = np.arccos(c)
    if a < 1e-6:
        return A.copy()
    ax = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * np.sin(a))
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    b = a * k
    return A @ (np.eye(3) + np.sin(b) * K + (1 - np.cos(b)) * K @ K)


def mat(R, p):
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, p
    return M


def noise(t, seed, hz):
    """부드러운 흔들림(-1~1)"""
    rs = np.random.RandomState(seed)
    a, p = rs.uniform(0.6, 1.0, 4), rs.uniform(0, 6.283, 4)
    return float(sum(a[i] * np.sin(6.283 * hz * (0.6 + 0.37 * i) * t + p[i]) for i in range(4)) / 2.6)


if __name__ == "__main__":
    for t in (0, 1.04, 1.5, 1.8, 2.3, 2.7, 2.86, 3.1, 3.4, 3.78, 4.0, 4.32, 4.56, 5.0):
        print("t %.2f  rate %.3f  w %+.4f" % (t, rate(t), story(t)))
