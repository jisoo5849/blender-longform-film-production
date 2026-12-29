# -*- coding: utf-8 -*-
"""맞는 사람의 표정과, 주먹에 눌리는 살의 물리. 바깥 파이썬(scipy)으로 계산해 장마다의 얼굴을 out/acting.npz 에 담는다.
살은 머리뼈에 용수철로 붙은 막으로 본다: 눌리면 옆 살이 딸려 가고, 물결이 초속 약 3 m 로 얼굴을 건너간다."""
import sys
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

import common as cm
import face as fc
import moves as mv
from sdf import fist as _fist, grad


def fist(q):
    """맞히는 손(mv.HS)의 모양. 본은 왼손이라 오른손이면 좌우를 뒤집어 잰다"""
    return _fist(q * np.array([1.0, mv.SG, 1.0]))

T = np.arange(cm.N) / cm.FPS
# ── 표정 ── (화면 시각, 표정). 사이는 부드럽게 섞는다
YELL = dict(fc.FIGHT, jaw=9.0, lip_up=0.75, lip_down=0.55, corner_out=0.45)
NOTICE = dict(brow_up=0.35, brow_down=0.10, lid=0.78, lower=0.55, jaw=3.5, lip_up=0.12, lip_down=0.20, corner_out=0.10)
BRACE = dict(brow_down=1.0, squint=0.55, lid=0.44, lower=0.08, cheek_up=0.8, jaw=1.5, lip_up=0.78, lip_down=0.40, corner_out=0.85, corner_up=0.05)
HIT = dict(brow_down=1.0, squint=1.0, lid_L=0.47, lid_R=0.30, lower=0.08, cheek_up_L=0.5, cheek_up_R=1.2, jaw=7.0, lip_up=0.34, lip_down=0.46, corner_out=-0.15, corner_up=-0.2, pout=0.85, jaw_side=0.013, jaw_twist=7.0)
SLACK = dict(brow_down=0.85, squint=0.7, lid_L=0.47, lid_R=0.33, lower=0.08, cheek_up_L=0.4, cheek_up_R=0.9, jaw=8.5, lip_up=0.28, lip_down=0.46, pout=0.8, jaw_side=0.012, jaw_twist=6.0)
PAST = dict(brow_down=0.95, squint=0.35, lid=0.42, lower=0.10, cheek_up=0.2, jaw=4.0, lip_up=0.10, lip_down=0.20, pout=0.5, jaw_side=0.005, jaw_twist=2.0)
OUT_ = dict(brow_sad=0.4, lid=0.22, lower=0.2, jaw=11.0, lip_up=0.15, lip_down=0.35, pout=0.2, jaw_side=0.003)
FACE = [(0.0, fc.FIGHT), (0.28, fc.FIGHT), (0.46, YELL), (0.74, YELL), (1.00, fc.FIGHT), (1.24, fc.FIGHT), (1.52, NOTICE), (1.80, NOTICE), (2.12, fc.SHOCK), (2.50, fc.SHOCK), (2.76, BRACE), (2.87, BRACE), (3.06, HIT), (3.45, HIT), (3.80, SLACK), (4.12, PAST), (4.32, PAST), (4.60, OUT_), (5.0, OUT_)]
NAMES = sorted({k for _, e in FACE for k in e})
DEF = dict(lid=0.62, lower=0.5)


def mood(t):
    i = min(max(np.searchsorted([f[0] for f in FACE], t, "right") - 1, 0), len(FACE) - 2)
    (a, x), (b, y) = FACE[i], FACE[i + 1]
    k = float(cm.ease(t, a, b))
    def val(e, n):                                                 # 한쪽만 적은 값(_L, _R)이 없으면 양쪽에 같은 값을 쓴다
        return e.get(n, e.get(n[:-2], DEF.get(n[:-2], 0.0)) if n[-2:] in ("_L", "_R") else DEF.get(n, 0.0))
    return {n: val(x, n) * (1 - k) + val(y, n) * k for n in NAMES}


GAZE = cm.Track([(0.0, (-8, 2)), (1.3, (-9, 1)), (1.6, (-10, 2)), (1.98, (-23, 4)), (2.80, (-22, 4)), (3.0, (-14, 2)), (3.4, (-6, 3)), (4.1, (6, 9)), (5.0, (5, 8))])      # 눈동자: (왼쪽 +, 아래 +) 도


# ── 살의 성질 ──
def stiffness():
    """머리뼈에 붙은 세기(그 살이 혼자 떨리는 빠르기, Hz)"""
    al, la = np.abs(fc.LONV), fc.LATV
    b = lambda x, s: np.exp(-(x / s) ** 2)  # noqa: E731
    f = np.full(fc.NV, 12.5)
    f = f + 34 * fc.up01(la, 12, 24)                                                                 # 이마
    f = f + 26 * fc.up01(al, 72, 104)                                                                # 귀 쪽
    f = f + 9 * b(al, 7) * b(la + 5, 12)                                                             # 콧대
    f = f + 7 * b(al, 14) * b(la + 48, 8)                                                            # 턱 끝
    f = f + 12 * fc.up01(-la, 58, 74)
    f = f - 2.5 * b(al, 20) * b(la - fc.LAT_M, 7)                                                    # 입술은 무르다
    return f


def limits(P):
    """살이 뼈와 이에 막히는 두께(m), 옆으로 끌려갈 수 있는 거리(m)"""
    al, la = np.abs(fc.LONV), fc.LATV
    b = lambda x, s: np.exp(-(x / s) ** 2)  # noqa: E731
    d = np.linalg.norm(P - mv.CONTACT, axis=1)
    cheek = b(al - 46, 24) * b(la + 20, 17)
    fore, eye = fc.up01(la, 14, 24), b(al - 21, 13) * b(la - 6.3, 9)
    h = 0.0065 + 0.0055 * cheek
    h = h * (1 - 0.6 * fore) * (1 - 0.86 * np.clip(eye * 1.3, 0, 1))
    back = np.linalg.norm(P - mv.CONTACT - np.array([-0.022, -0.006, 0.004]), axis=1)                 # 얼굴이 돌면 주먹은 귀 쪽으로 옮겨 닿는다
    h = h + 0.034 * np.maximum(b(d, 0.040), 0.8 * b(back, 0.040))
    s = 0.013 + 0.012 * cheek + 0.010 * b(al, 24) * b(la - fc.LAT_M, 12)
    s = s * (1 - 0.8 * fore) * (1 - 0.75 * np.clip(eye * 1.3, 0, 1)) * (1 - 0.8 * fc.up01(al, 74, 106))
    return h, s + 0.012 * b(d, 0.045)


def laplace(P, F):
    """이웃한 살끼리 당기는 힘(코탄젠트) 과 점마다의 넓이"""
    A = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]])
    n, I, K, S, M = len(P), [], [], [], np.zeros(len(P))
    for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
        i, j, k = A[:, a], A[:, b], A[:, c]
        u, v = P[i] - P[k], P[j] - P[k]
        cr = np.linalg.norm(np.cross(u, v), axis=1)
        w = np.clip(0.5 * (u * v).sum(1) / np.maximum(cr, 1e-12), 0.02, 6.0)
        I += [i, j, i, j]; K += [j, i, i, j]; S += [-w, -w, w, w]
        np.add.at(M, k, cr / 6)
    return sp.csr_matrix((np.concatenate(S), (np.concatenate(I), np.concatenate(K))), shape=(n, n)), M


def vnormals(P, F):
    n = np.zeros_like(P)
    c = np.cross(P[F[:, 2]] - P[F[:, 0]], P[F[:, 3]] - P[F[:, 1]])
    for q in range(4):
        np.add.at(n, F[:, q], c)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


LIPSOFT = np.exp(-((np.abs(fc.LONV)) / 17.0) ** 4) * np.exp(-((fc.LATV - fc.LAT_M) / 7.0) ** 2)      # 입술에는 주름을 넣지 않는다
WAVE, ZETA, SMEAR, RUB, SWELL = 3.1, 0.13, 0.0035, 0.45, 0.8


def crush(W1=0.30, dt=0.0003, log=True):
    """주먹이 닿고 떨어진 뒤까지. 돌려주는 것: {장 번호: 살갗의 점(머리 기준)}"""
    k = mv.SCALE["B"]
    ws = np.array([float(cm.story(t)) for t in T])
    use = [i for i in range(cm.N) if -0.002 <= ws[i] <= W1]
    first = use[0] - 1
    tk = [first] + use + [use[-1] + 1]
    SH = {i: fc.shape(mood(T[i])) for i in tk}                     # 물리가 없을 때의 얼굴
    P0 = SH[use[0]]
    F = np.array([f for f in fc.FACES if len(set(f)) == 4])
    C, M = laplace(P0, F)
    live = (np.abs(fc.LONV) < 118) & (fc.LATV < 48) & (fc.LATV > -72)
    I = np.where(live)[0]
    w2, z = (2 * np.pi * stiffness()[I]) ** 2, 2 * ZETA * 2 * np.pi * stiffness()[I]
    Cl, Ml = C[I][:, I], M[I]
    A = sp.diags(Ml * (1 + dt * dt * w2 + dt * z)) + Cl * (dt * dt * WAVE ** 2 + dt * SMEAR)
    lu = sla.splu(A.tocsc())
    Kst = sp.diags(Ml * w2) + Cl * WAVE ** 2
    Dst = sp.diags(Ml * z) + Cl * SMEAR
    soft = np.clip((26 - stiffness()[I]) / 14, 0, 1)

    def target(w, Hm):
        j = int(np.clip(np.searchsorted(ws, w, "right") - 1, tk[0], tk[-2]))
        j = max([q for q in tk if q <= j])
        n = tk[tk.index(j) + 1]
        s = np.clip((w - ws[j]) / (ws[n] - ws[j]), 0, 1)
        return SH[j] * (1 - s) + SH[n] * s

    def world_(P, H): return (P * k) @ H[:3, :3].T + H[:3, 3]

    w = ws[first] if ws[first] > -0.004 else -0.004
    H = mv.headc("B", w)
    L = target(w, H)
    X = world_(L[I], H)
    V = np.zeros_like(X)
    Tp, G0 = X.copy(), mv.body("A", w)["hand_" + mv.HS]
    ctr = mv.CONTACT
    out, left, t0, deep = {}, list(use), time.time(), 0.0
    N0 = vnormals(P0, F)[I]
    d0 = np.linalg.norm(P0[I] - ctr, axis=1)
    bone, slide = (q[I] for q in limits(P0))
    ring = (d0 / 0.034) ** 2 * np.exp(1 - (d0 / 0.034) ** 2) * soft * (0.45 + 0.75 * fc.up01(P0[I][:, 0], 0.030, 0.085))      # 밀려난 살이 부푸는 자리: 앞(입) 쪽으로 더
    push_ = 0.0
    while left:
        w1 = w + dt
        H = mv.headc("B", w1)
        L = target(w1, H)[I]
        L = L + N0 * (ring * push_)[:, None]
        Tn = world_(L, H)
        Tv = (Tn - Tp) / dt
        rhs = Ml[:, None] * V - dt * (Kst @ (X - Tn)) + dt * (Dst @ Tv)
        V = lu.solve(rhs)
        X = X + dt * V
        G = mv.body("A", w1)["hand_" + mv.HS]
        near = np.where(np.linalg.norm(X - (G[:3, 3] + G[:3, 0] * 0.06), axis=1) < 0.105)[0]
        if len(near) and w1 < 0.105:
            q = (X[near] - G[:3, 3]) @ G[:3, :3] / mv.SCALE["A"]
            d = fist(q) * mv.SCALE["A"] - 0.0008
            hit = d < 0
            if hit.any():
                n = grad(fist, q[hit]) @ G[:3, :3].T
                i = near[hit]
                back = (q[hit] * mv.SCALE["A"]) @ G0[:3, :3].T + G0[:3, 3]
                fv = ((q[hit] * mv.SCALE["A"]) @ G[:3, :3].T + G[:3, 3] - back) / dt      # 주먹 표면의 빠르기
                X[i] -= d[hit][:, None] * n
                r = V[i] - fv
                vn = (r * n).sum(1, keepdims=True)
                r = (r - vn * n) * (1 - RUB) + np.maximum(vn, 0) * n
                V[i] = fv + r
        Lx = (X - H[:3, 3]) @ H[:3, :3] / k                        # 머리 기준으로 돌려서 눈알·잇몸에 막히게
        before = Lx.copy()
        base = L - N0 * (ring * push_)[:, None]
        u = Lx - base
        inn = -(u * N0).sum(1)
        t = u + N0 * inn[:, None]
        m = np.linalg.norm(t, axis=1) / slide
        t = t * np.where(m > 0.6, (0.6 + 0.4 * np.tanh((m - 0.6) / 0.4)) / np.maximum(m, 1e-9), 1)[:, None]
        soft_in = np.where(inn > 0.6 * bone, bone * (0.6 + 0.4 * np.tanh((inn / bone - 0.6) / 0.4)), inn)
        Lx = base + t - N0 * soft_in[:, None]
        moved = np.linalg.norm(Lx - before, axis=1) > 1e-7
        for sg in (1, -1):
            c = fc.EYE * (1, sg, 1)
            r = np.linalg.norm(Lx - c, axis=1)
            b = r < fc.R_EYE + 0.0009
            Lx[b] = c + (Lx[b] - c) * ((fc.R_EYE + 0.0009) / r[b])[:, None]
            moved |= b
        e = np.sqrt(((Lx[:, 0] - 0.046) / 0.0400) ** 2 + ((Lx[:, 1] - 0.006 * min(1, max(0, w1 / 0.008))) / 0.0265) ** 2)
        b = (e < 1) & (Lx[:, 2] < -0.050) & (Lx[:, 2] > -0.092) & (Lx[:, 0] > 0.030)
        Lx[b, 0] = 0.046 + (Lx[b, 0] - 0.046) / e[b]
        Lx[b, 1] = 0.006 + (Lx[b, 1] - 0.006) / e[b]
        moved |= b
        if moved.any():                                            # 막힌 쪽으로는 더 못 간다
            Xn = world_(Lx[moved], H)
            n = Xn - X[moved]
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
            vn = ((V[moved] - Tv[moved]) * n).sum(1, keepdims=True)
            V[moved] -= np.minimum(vn, 0) * n
            X[moved] = Xn
        inn = np.maximum(soft_in - 0.002, 0)
        vol = (inn * Ml).sum() / max((ring * Ml).sum(), 1e-9)
        push_ += (min(SWELL * vol, 0.013) - push_) * dt / 0.0025 if w1 < 0.066 else -push_ * dt / 0.02
        deep = max(deep, soft_in[d0 < 0.03].max())
        while left and ws[left[0]] <= w1 + 1e-9:
            j = left.pop(0)
            P = SH[j].copy()
            P[I] = Lx
            out[j] = P
        Tp, G0, w = Tn, G, w1
    # 접힌 살의 가장자리를 곱게: 주먹이 닿은 곳은 두고, 나머지 움직임만 이웃과 섞는다
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]])
    n = len(P0)
    Nb = sp.coo_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    Nb.data[:] = 1
    deg = np.asarray(Nb.sum(1)).ravel()[:, None]
    ridges = cm.Track([(0.003, 0.0), (0.011, 1.0), (0.030, 1.0), (0.048, 0.75), (0.064, 0.0)])      # 주먹 앞으로 몰리는 주름의 세기
    for j in out:
        H, G = mv.headc("B", ws[j]), mv.body("A", ws[j])["hand_" + mv.HS]
        q = (world_(out[j], H) - G[:3, 3]) @ G[:3, :3] / mv.SCALE["A"]
        close = np.linalg.norm(q - (0.06, 0, 0), axis=1) < 0.12
        d = np.full(n, 1.0)
        d[close] = fist(q[close])
        free = np.clip((d - 0.002) / 0.008, 0, 1)[:, None]         # 주먹에서 1cm 밖부터 온전히 섞는다
        u = out[j] - SH[j]
        for _ in range(14):
            u = u + 0.55 * free * (Nb @ u / deg - u)
        Q = SH[j] + u
        k1 = ridges(ws[j])
        if k1 > 0.01:                                              # 밀린 살이 주먹 앞에서 겹겹이 접힌다
            Hl = H[:3, :3].T
            m = Hl @ G[:3, 0]
            near = np.linalg.norm(q - (0.06, 0, 0), axis=1) < 0.16
            e = np.full(n, 1.0)
            e[near] = fist(q[near])
            c = Hl @ (G[:3, :3] @ np.array([0.075, 0, -0.004]) + G[:3, 3] - H[:3, 3]) / k
            v = Q - c
            ahead = fc.up01((v @ m) / np.maximum(np.linalg.norm(v, axis=1), 1e-9), 0.15, 0.62)
            nm = vnormals(Q, F)
            side_ = np.cross(m, nm)
            th = np.arctan2((v * side_).sum(1), v @ m)             # 주먹 둘레의 각도. 주름의 간격과 깊이를 고르지 않게 한다
            wob = e + 0.0024 * np.sin(5.0 * th + 0.8) + 0.0012 * np.sin(11.0 * th + 2.1)
            fold = np.exp(-e / 0.024) * fc.up01(e, 0.001, 0.008) * (0.5 - 0.5 * np.cos(2 * np.pi * (wob - 0.002) / 0.0165)) * (0.72 + 0.28 * np.sin(4.0 * th + 1.7))
            fleshy = np.clip((22 - stiffness()) / 9, 0, 1) * live * (1 - np.clip(LIPSOFT * 1.4, 0, 1))
            Q = Q + nm * (0.0056 * k1 * fold * ahead * fleshy)[:, None]
        out[j] = Q
    if log:
        print("물리 %.1f초, 가장 깊이 눌린 곳 %.1f mm, 장 %d~%d" % (time.time() - t0, deep * 1000, use[0] + 1, use[-1] + 1))
    return out


def tuck(Q, F):
    """눌린 볼 살 밖으로 비어져 나온 이와 입속을 안으로 들인다"""
    from scipy.spatial import cKDTree
    P = Q[:fc.NV]
    nm = vnormals(P, F)
    zone = np.where((np.abs(fc.LONV) < 85) & (fc.LATV < 2) & (fc.LATV > -66))[0]
    tree, s0, moved = cKDTree(P[zone]), fc.NV + len(fc.RIM_S), 0
    for t in range(24):                                            # 이 하나씩 통째로
        i = slice(s0 + 8 * t, s0 + 8 * t + 8)
        v = zone[tree.query(Q[i])[1]]
        s = ((Q[i] - P[v]) * nm[v]).sum(1)
        ex = s.max() + 0.0030
        if ex > 0.001:
            Q[i] = Q[i] - nm[v[s.argmax()]] * min(ex, 0.03)
            moved += 1
    i = slice(s0 + 192, len(Q))
    v = zone[tree.query(Q[i])[1]]
    s = ((Q[i] - P[v]) * nm[v]).sum(1) + 0.0035
    Q[i] = Q[i] - nm[v] * np.clip(s, 0, 0.03)[:, None]
    return Q, moved


if __name__ == "__main__":
    t0 = time.time()
    hit = crush()
    Q, tucked = [], []
    FQ = np.array([f for f in fc.FACES if len(set(f)) == 4])
    for i in range(cm.N):
        e = mood(T[i])
        q = fc.full(hit[i] if i in hit else fc.shape(e), e)
        if i in hit:
            q, m = tuck(q, FQ)
            tucked.append(m)
        Q.append(q)
    Q = np.array(Q, np.float32)
    np.savez("../out/acting.npz", P=Q, gaze=np.array([GAZE(t) for t in T]))
    print("안으로 들인 이:", tucked)
    print("표정 %d장, 점 %d, 전체 %.0f초" % (len(Q), Q.shape[1], time.time() - t0))
