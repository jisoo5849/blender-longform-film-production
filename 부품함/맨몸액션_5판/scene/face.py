# -*- coding: utf-8 -*-
"""얼굴. 앞 +X, 왼쪽 +Y, 위 +Z, 원점은 두 귀 사이. 눈과 입은 갈라진 틈이라 뜨고 감고 벌릴 수 있다.
경도(lon)·위도(lat) 그물로 만들어 살갗이 뼈 위를 미끄러지게 한다. 단위 m, 도."""
import numpy as np
from sdf import cap, ell, side, smax, smin

O = np.array([0.0, 0.0, -0.010])                                  # 그물이 퍼져 나가는 가운데
EYE, R_EYE, R_LID = np.array([0.0705, 0.0315, 0.0]), 0.0126, 0.0141
LAT_M, LAT_E = -31.0, 6.3                                         # 입과 눈의 틈이 있는 줄
LON_M, LON_E = 15.4, (11.0, 31.5)                                 # 입꼬리, 눈의 안쪽·바깥쪽 끝
TONE = dict(skin=0.62, hair=0.30, brow=0.10, lip=0.44, dark=0.015, tooth=0.78, lash=0.06)


def head_sdf(P):
    Q = side(P)
    d = ell(P, (-0.016, 0, 0.030), (0.098, 0.076, 0.088))                                              # 머리통
    d = smin(d, ell(P, (0.020, 0, -0.030), (0.069, 0.060, 0.084)), 0.03)                               # 얼굴
    d = smin(d, cap(Q, (-0.004, 0.052, -0.058), (0.066, 0.018, -0.103), 0.019, 0.016), 0.024)          # 턱선
    d = smin(d, ell(P, (0.076, 0, -0.103), (0.018, 0.021, 0.016)), 0.016)                              # 턱 끝
    d = smin(d, ell(P, (0.026, 0, 0.018), (0.056, 0.0675, 0.046)), 0.02)                                # 관자놀이
    d = smin(d, ell(Q, (0.048, 0.0455, -0.022), (0.022, 0.019, 0.015)), 0.028)                          # 광대
    d = smin(d, cap(Q, (0.081, 0.009, 0.021), (0.0585, 0.0465, 0.020), 0.0100, 0.0085), 0.020)           # 눈썹뼈
    d = smax(d, -ell(Q, (0.097, 0.0315, -0.001), (0.0215, 0.0205, 0.0140)), 0.012)                     # 눈구멍
    d = smin(d, ell(P, (0.062, 0, -0.070), (0.034, 0.034, 0.028)), 0.02)                               # 입 둘레
    d = smin(d, cap(P, (0.083, 0, 0.012), (0.1085, 0, -0.030), 0.0078, 0.0108), 0.011)                 # 콧대
    d = smin(d, ell(Q, (0.0965, 0.0125, -0.0375), (0.0115, 0.0072, 0.0078)), 0.007)                    # 콧볼
    d = smin(d, cap(P, (-0.028, 0, -0.05), (-0.034, 0, -0.088), 0.050, 0.046), 0.03)                    # 목
    return smin(d, np.linalg.norm(Q - EYE, axis=1) - R_LID, 0.003)                                     # 감은 눈꺼풀


def steps(*seg):
    out = [seg[0][0]]
    for a, b, n in seg:
        out += list(np.linspace(a, b, n + 1)[1:])
    return np.array(out)


LAT = steps((-90, -55, 12), (-55, LAT_M, 26), (LAT_M, LAT_E, 44), (LAT_E, 32, 28), (32, 56, 22), (56, 90, 11))
_h = [0, LON_E[0], LON_M, LON_E[1], 66, 180]
_p = steps((0, LON_E[0], 13), (LON_E[0], LON_M, 6), (LON_M, LON_E[1], 19), (LON_E[1], 66, 36), (66, 104, 22), (104, 180, 18))
LON = np.concatenate([-_p[::-1][:-1], _p[:-1]])                    # -180 … 180(뒤에서 맞물린다)
NL, NA = len(LON), len(LAT)
JM, JE = int(np.argmin(abs(LAT - LAT_M))), int(np.argmin(abs(LAT - LAT_E)))


def dirs(lon, lat):
    a, b = np.radians(lon), np.radians(lat)
    return np.stack([np.cos(b) * np.cos(a), np.cos(b) * np.sin(a), np.sin(b)], axis=-1)


def _radius():
    """가운데에서 살갗까지. 가장 바깥에서 만나는 곳"""
    lo, la = np.meshgrid(LON, LAT)
    D = dirs(lo, la).reshape(-1, 3)
    ts = np.linspace(0.030, 0.260, 116)
    S = np.stack([head_sdf(O + D * t) for t in ts])
    out = (S[:-1] < 0) & (S[1:] >= 0)
    i = len(ts) - 2 - np.argmax(out[::-1], axis=0)
    a, b = ts[i], ts[i + 1]
    for _ in range(18):
        m = (a + b) / 2
        neg = head_sdf(O + D * m[:, None]) < 0
        a, b = np.where(neg, m, a), np.where(neg, b, m)
    return ((a + b) / 2).reshape(NA, NL)


R0 = _radius()


def sample(G, lon, lat):
    """그물 값을 (경도, 위도)에서 읽는다"""
    lon = (lon + 180) % 360 - 180
    x = np.interp(lon, np.append(LON, 180.0), np.arange(NL + 1.0))
    y = np.interp(lat, LAT, np.arange(NA * 1.0))
    i, j = np.minimum(x.astype(int), NL - 1), np.minimum(y.astype(int), NA - 2)
    u, v, i2 = x - i, y - j, (i + 1) % NL
    return (G[j, i] * (1 - u) + G[j, i2] * u) * (1 - v) + (G[j + 1, i] * (1 - u) + G[j + 1, i2] * u) * v


# ── 그물의 점과 면 ── 틈에서는 점이 위아래로 둘이 된다
def _grid():
    lo, la = np.meshgrid(LON, LAT)
    lon, lat = list(lo.ravel()), list(la.ravel())
    dn = np.arange(NA * NL).reshape(NA, NL)
    up = dn.copy()
    slits = {}
    for name, j, a, b in (("mouth", JM, -LON_M, LON_M), ("eye_L", JE, LON_E[0], LON_E[1]), ("eye_R", JE, -LON_E[1], -LON_E[0])):
        cols = [i for i in range(NL) if a + 1e-6 < LON[i] < b - 1e-6]
        for i in cols:
            up[j, i] = len(lon)
            lon.append(LON[i]); lat.append(LAT[j])
        slits[name] = dict(up=[up[j, i] for i in cols], dn=[dn[j, i] for i in cols], ends=(dn[j, cols[0] - 1], dn[j, cols[-1] + 1]))
    F = []
    for j in range(NA - 1):
        for i in range(NL):
            k = (i + 1) % NL
            F.append((up[j, i], up[j, k], dn[j + 1, k], dn[j + 1, i]))
    lon, lat = np.array(lon), np.array(lat)
    upper = np.zeros(len(lon), int)                                # 틈의 윗줄 +1, 아랫줄 -1
    for s in slits.values():
        upper[s["up"]], upper[s["dn"]] = 1, -1
    return lon, lat, np.array(F), slits, upper


LONV, LATV, FACES, SLITS, UPPER = _grid()
NV = len(LONV)


def bell(x, s): return np.exp(-(x / s) ** 2)
def up01(x, a, b): k = np.clip((x - a) / (b - a), 0, 1); return k * k * (3 - 2 * k)


_al = np.abs(LONV)
_sg = np.sign(LONV)
ABOVE = np.where((UPPER != 0) & (LATV < 0), UPPER > 0, LATV > LAT_M)      # 입 줄보다 위인가(눈의 틈은 언제나 위)
_mprof = np.sqrt(np.clip(1 - (LONV / LON_M) ** 2, 0, 1))
_hw = 12.0 + 3.0 * up01(_al, LON_M, LON_M + 20)                     # 입꼬리 둘레에서는 볼이 부드럽게 늘어난다
_far = up01(np.abs(LATV - LAT_M), 0, _hw)
W_JAW = 0.5 + 0.5 * np.where(ABOVE, -1, 1) * (_mprof + (1 - _mprof) * _far)
W_JAW = W_JAW * (1 - up01(_al, 50, 92)) * up01(LATV, -84, -60)
LIPS = np.where(ABOVE, bell(LATV - LAT_M - 1.9, 2.5), bell(LATV - LAT_M + 2.6, 3.1)) * np.clip(1 - (LONV / (LON_M + 1.5)) ** 2, 0, 1) ** 0.55
HAIRLINE = np.interp(_al, [0, 28, 42, 58, 70, 78, 84, 100, 122, 180], [50, 49, 44, 38, 28, 10, 4, 6, -12, -20])
HAIR = up01(LATV, HAIRLINE - 2.6, HAIRLINE + 2.6)
HAIRVOL = 0.22 * HAIR + 0.78 * up01(LATV, HAIRLINE - 1.0, HAIRLINE + 17.0) * (1 - 0.75 * bell(_al - 92, 16) * bell(LATV - 6, 16))      # 이마 끝에서는 얇고 위로 갈수록 두껍다. 귀는 덮지 않는다
HAIR_H = 0.0120                                                    # 머리카락의 두께(뒤로 넘긴 짧은 머리)
_browc = np.interp(_al, [7, 14, 24, 34, 40], [21.0, 23.0, 24.8, 22.6, 19.5])
BROW = bell(LATV - _browc, 2.1) * up01(_al, 6, 9) * (1 - up01(_al, 35, 40))


def shape(e):
    """표정 → 살갗의 점. e: 값이 든 dict. 눈·눈썹은 _L _R 로 따로 줄 수 있다"""
    g = lambda k, d=0.0: e.get(k, d)  # noqa: E731
    lon, lat = LONV.copy(), LATV.copy()
    L = LONV > 0
    for s, on in (("_L", L), ("_R", ~L)):
        up, down, squeeze = g("brow_up" + s, g("brow_up")), g("brow_down" + s, g("brow_down")), g("cheek_up" + s, g("cheek_up"))
        inn = g("brow_sad" + s, g("brow_sad"))
        forehead = np.where(LATV > 23, 1 - up01(LATV, 23, 50), up01(LATV, 9.5, 23))
        lat += on * forehead * (1 - up01(_al, 40, 62)) * (up * (4.6 + 1.6 * bell(_al - 24, 14)) + inn * 6.0 * bell(_al - 8, 9) - down * (4.4 * bell(_al - 9, 12) + 1.6))
        lon -= on * _sg * down * 2.6 * bell(_al - 11, 7) * bell(LATV - 21, 8)
        lat += on * squeeze * 3.4 * bell(_al - 30, 14) * bell(LATV + 9, 10)
    smile, wide = g("corner_up"), g("corner_out")
    c = bell(_al - LON_M, 8.5) * bell(LATV - LAT_M, 9)
    lat += c * smile * 4.0
    lon += c * _sg * wide * 4.6
    lip_up, lip_dn = g("lip_up"), g("lip_down")
    lat += np.where(ABOVE, lip_up * _mprof ** 0.8 * np.clip(1 - (LATV - LAT_M) / 11.0, 0, 1) * 4.6, -lip_dn * _mprof ** 0.8 * np.clip(1 - (LAT_M - LATV) / 13.0, 0, 1) * 4.6) * (np.abs(LATV - LAT_M) < 14)
    lat = np.maximum(lat, -90)
    r = sample(R0, lon, np.clip(lat, -90, 90))
    r = r + HAIRVOL * HAIR_H + BROW * 0.0011 + LIPS * (0.0042 + 0.0050 * g("pout"))
    bu, bd = max(g("brow_up"), g("brow_up_L"), g("brow_up_R")), max(g("brow_down"), g("brow_down_L"), g("brow_down_R"))
    r = r - 0.0011 * bu * (0.5 + 0.5 * np.cos((LATV - 30.5) / 5.2 * 2 * np.pi)) * bell(LATV - 36, 7.5) * (1 - up01(_al, 24, 40)) * (1 - HAIR)      # 이마 주름
    r = r - 0.0019 * bd * bell(_al - 4.2, 1.5) * bell(LATV - 19, 6)                                    # 미간
    sq = g("squint")
    if sq:                                                         # 질끈: 눈꼬리에서 퍼지는 주름, 콧등 주름
        dx, dy = _al - 33.0, LATV - 6.0
        far, ang = np.hypot(dx, dy), np.degrees(np.arctan2(dy, dx))
        r = r - 0.0016 * sq * (0.5 + 0.5 * np.cos(np.radians(ang * 9.0 + 40))) * bell(far - 9.5, 5.0) * (1 - up01(np.abs(ang), 38, 74)) * up01(far, 3.5, 7.5)
        r = r - 0.0013 * sq * (0.5 + 0.5 * np.cos((LATV - 11.5) / 3.4 * 2 * np.pi)) * bell(_al, 7.5) * bell(LATV - 11.5, 5.5)
    gr = max(g("corner_out"), g("lip_up")) * 0.8 + 0.12
    _nl = np.interp(LATV, [-40, -31, -24, -17], [24, 21.5, 17.0, 11.5])
    r = r - 0.0026 * gr * bell(_al - _nl, 2.0) * up01(LATV, -43, -34) * (1 - up01(LATV, -20, -14))     # 팔자 주름
    P = O + dirs(lon, lat) * r[:, None]
    P[:, 0] += LIPS * 0.004 * g("pout")
    for s, sg in (("_L", 1), ("_R", -1)):                          # 눈꺼풀: 눈알 위를 미끄러진다
        op, lo = g("lid" + s, g("lid", 0.62)), g("lower" + s, g("lower", 0.5))
        C = EYE * (1, sg, 1)
        near = np.where((LONV * sg > 4) & (LONV * sg < 42) & (np.abs(LATV - LAT_E) < 17))[0]
        q = P[near] - C
        rho = np.linalg.norm(q, axis=1)
        a, b = np.degrees(np.arctan2(q[:, 1] * sg, q[:, 0])), np.degrees(np.arcsin(q[:, 2] / rho))
        t = np.clip(np.abs(LATV[near] - LAT_E) / 15.5, 0, 1)
        x = (np.clip((LONV[near] * sg - LON_E[0]) / (LON_E[1] - LON_E[0]), -0.4, 1.4) + 0.30 * t) / (1 + 0.60 * t)      # 틈에서 멀수록 넓고 부드럽게
        prof = np.clip(4 * x * (1 - x), 0, 1) ** (0.62 + 1.3 * t)
        above = np.where(UPPER[near] != 0, UPPER[near] > 0, LATV[near] > LAT_E)
        U, D = (-2.5 + 37.5 * op) * prof, (-2.5 - 13.0 * lo) * prof      # 감으면 같은 줄에서 만난다
        b2 = b + np.where(above, U, D) * (1 - t * t * (3 - 2 * t))
        rho2 = np.where(rho < R_LID * 1.25, np.maximum(rho, R_LID), rho)
        d = np.stack([np.cos(np.radians(b2)) * np.cos(np.radians(a)), sg * np.cos(np.radians(b2)) * np.sin(np.radians(a)), np.sin(np.radians(b2))], axis=1)
        P[near] = C + d * rho2[:, None]
    return jaw(P, W_JAW, e)


HINGE = np.array([0.004, 0.0, -0.024])


def jaw(P, w, e):
    """아래턱: 벌리기(도), 옆으로 밀림(m, 왼쪽 +), 옆으로 틀어짐(도)"""
    a, y, t = np.radians(e.get("jaw", 0.0)) * w, e.get("jaw_side", 0.0) * w, np.radians(e.get("jaw_twist", 0.0)) * w
    Q = P - HINGE
    c, s = np.cos(a), np.sin(a)
    Q = np.stack([Q[:, 0] * c + Q[:, 2] * s, Q[:, 1], -Q[:, 0] * s + Q[:, 2] * c], axis=1)              # 앞이 아래로
    c, s = np.cos(t), np.sin(t)
    Q = np.stack([Q[:, 0] * c - Q[:, 1] * s, Q[:, 0] * s + Q[:, 1] * c, Q[:, 2]], axis=1)
    return Q + HINGE + np.stack([0 * y, y, 0 * y], axis=1)


# ── 틈의 안쪽 ── 입술과 눈꺼풀의 두께
def _rim():
    F, src, kind = [], [], []                                      # 새 점: (원래 점, 종류)
    n = NV
    for name, s in SLITS.items():
        eye = name != "mouth"
        for q in ("up", "dn"):
            line = [s["ends"][0]] + list(s[q]) + [s["ends"][1]]
            prev = line
            for ring in range(1 if eye else 3):
                new = list(range(n, n + len(line)))
                n += len(line)
                src += line
                kind += [(name, q, ring)] * len(line)
                for i in range(len(line) - 1):
                    f = (prev[i], prev[i + 1], new[i + 1], new[i])
                    F.append(f if q == "up" else f[::-1])
                prev = new
    return np.array(F), np.array(src), kind


RIM_F, RIM_S, RIM_K = _rim()
_eyeL = np.array([k[0] == "eye_L" for k in RIM_K]); _eyeR = np.array([k[0] == "eye_R" for k in RIM_K])
_ring = np.array([k[2] for k in RIM_K]); _mup = np.array([k[1] == "up" for k in RIM_K])


def rim(P):
    B = P[RIM_S]
    out = B.copy()
    m = ~(_eyeL | _eyeR)
    dx, dz = np.array([0.0035, 0.0085, 0.020]), np.array([0.0012, 0.0010, -0.003])
    out[m, 0] -= dx[_ring[m]]
    out[m, 2] += np.where(_mup[m], -1, 1) * dz[_ring[m]] * 0.6
    for on, sg in ((_eyeL, 1), (_eyeR, -1)):
        q = B[on] - EYE * (1, sg, 1)
        out[on] = EYE * (1, sg, 1) + q * ((R_EYE - 0.0004) / np.linalg.norm(q, axis=1))[:, None]
    return out


def tones():
    t = np.full(NV, TONE["skin"])
    t = t * (1 - HAIR) + TONE["hair"] * HAIR
    lip = np.clip(np.where(ABOVE, 1 - up01(LATV - LAT_M, 3.2, 4.4), 1 - up01(LAT_M - LATV, 4.4, 5.8)) * (np.abs(LATV - LAT_M) < 9) * (1 - up01(_al, LON_M - 1.5, LON_M + 0.8)), 0, 1)
    t = t * (1 - lip) + TONE["lip"] * lip
    t = t * (1 - np.clip(BROW * 1.7 - 0.35, 0, 1)) + TONE["brow"] * np.clip(BROW * 1.7 - 0.35, 0, 1)
    r = np.array([{"mouth": [0.30, 0.10, 0.02][k[2]]}.get(k[0], TONE["lash"]) for k in RIM_K])
    for q in ("eye_L", "eye_R"):
        t[SLITS[q]["up"]] = TONE["lash"]
        t[SLITS[q]["dn"]] = 0.22
    return np.concatenate([t, r])


# ── 이와 입속 ──
def _boxes(cs, half, yaw):
    V, F = [], []
    for c, h, a in zip(cs, half, yaw):
        n = len(V) * 1
        q = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
        base = sum(len(v) for v in V)
        V.append(q * h @ np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]]) + c)
        F += [tuple(base + i for i in f) for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))]
    return np.concatenate(V), F


def _teeth(z, h):
    ph = np.radians(np.linspace(-62, 62, 12))
    c = np.stack([0.050 + 0.0385 * np.cos(ph), 0.0265 * np.sin(ph), np.full(12, z)], axis=1)
    hw = np.interp(np.abs(ph), [0, 0.2, 1.1], [0.0038, 0.0033, 0.0028])
    return _boxes(c, np.stack([np.full(12, 0.0026), hw, np.full(12, h)], axis=1), np.arctan2(np.sin(ph) / 0.0265, np.cos(ph) / 0.0385))


TU, TUF = _teeth(-0.0655, 0.0058)
TD, TDF = _teeth(-0.0775, 0.0056)
_u, _v = np.meshgrid(np.linspace(0, 2 * np.pi, 24, endpoint=False), np.linspace(-np.pi / 2, np.pi / 2, 12))
CAV = np.stack([0.050 + 0.030 * np.cos(_v) * np.cos(_u), 0.0265 * np.cos(_v) * np.sin(_u), -0.071 + 0.023 * np.sin(_v)], axis=-1).reshape(-1, 3)
CAVF = [(j * 24 + i, j * 24 + (i + 1) % 24, (j + 1) * 24 + (i + 1) % 24, (j + 1) * 24 + i) for j in range(11) for i in range(24)]


def inside(e):
    """이 윗줄(고정), 아랫줄(턱을 따라간다), 어두운 입속"""
    one = np.ones
    return np.concatenate([TU, jaw(TD, one(len(TD)), e), jaw(CAV, one(len(CAV)) * 0.5, e)])


def assemble():
    F = [tuple(int(i) for i in f) for f in FACES] + [tuple(int(i) for i in f) for f in RIM_F]
    F = [f for f in F if len(set(f)) == 4]
    n = NV + len(RIM_S)
    t = [tones()]
    for V, G, tone in ((TU, TUF, TONE["tooth"]), (TD, TDF, TONE["tooth"]), (CAV, CAVF, TONE["dark"])):
        F += [tuple(i + n for i in f) for f in G]
        n += len(V)
        t.append(np.full(len(V), tone))
    return F, np.concatenate(t)


def full(P, e):
    """살갗의 점(P) → 얼굴 전체의 점"""
    return np.concatenate([P, rim(P), inside(e)])


CALM = dict(lid=0.70, lower=0.5)
FIGHT = dict(brow_down=0.9, lid=0.46, lower=0.30, cheek_up=0.45, lip_up=0.66, lip_down=0.42, corner_out=0.75, corner_up=0.15, jaw=1.0)
SHOCK = dict(brow_up=1.0, brow_sad=0.30, lid=1.0, lower=0.62, jaw=13.0, lip_up=0.22, lip_down=0.30, corner_out=-0.10, corner_up=-0.35)
WINCE = dict(brow_down=1.0, brow_sad=0.35, squint=1.0, lid=0.0, lower=0.0, cheek_up=1.0, jaw=4.5, lip_up=0.80, lip_down=0.65, corner_out=0.95, corner_up=0.35)

if __name__ == "__main__":
    F, t = assemble()
    print("점", NV, "전체", len(t), "면", len(F), "그물", NA, "x", NL)
    np.savez("../out/face_try.npz", F=np.array(F), tone=t, **{k: full(shape(e), e) for k, e in dict(calm=CALM, fight=FIGHT, shock=SHOCK, wince=WINCE).items()})
