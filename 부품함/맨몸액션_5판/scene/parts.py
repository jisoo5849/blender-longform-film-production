# -*- coding: utf-8 -*-
"""움직이지 않는 모양(몸, 주먹, 귀)을 그물로 떠서 저장한다. 바깥 파이썬으로 돌린다"""
import numpy as np
from skimage.measure import marching_cubes
from sdf import body, cap, ell, fist, smax, smin
from moves import ARM0, BALL, J, UA, FA, TH, SH


def cut(f, lo, hi, h):
    ax = [np.arange(a, b + h, h) for a, b in zip(lo, hi)]
    G = np.stack(np.meshgrid(*ax, indexing="ij"), axis=-1)
    D = np.concatenate([f(c) for c in np.array_split(G.reshape(-1, 3), 40)]).reshape(G.shape[:3])
    V, F, _, _ = marching_cubes(D, 0.0, spacing=(h, h, h))
    V = V + np.array(lo)
    from scipy.sparse import coo_matrix
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    n = len(V)
    A = coo_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    A.data[:] = 1
    deg = np.asarray(A.sum(1)).ravel()[:, None]
    for q in range(14):                                            # 점을 고르게 펴고 다시 모양 위에 붙인다(그물 눈 자국이 사라진다)
        if q < 11:
            V = V + 0.6 * (A @ V / deg - V)
        g = np.stack([f(V + np.eye(3)[i] * h * 0.5) - f(V - np.eye(3)[i] * h * 0.5) for i in range(3)], axis=1)
        g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
        V = V - g * f(V)[:, None] * 0.9
    return V, F[:, ::-1]


def ear(P):
    a = np.radians(24)
    c = np.array([-0.010, 0.0795, -0.010])
    Q = P - c
    X = np.stack([Q[:, 0] * np.cos(a) + Q[:, 1] * np.sin(a), -Q[:, 0] * np.sin(a) + Q[:, 1] * np.cos(a), Q[:, 2] - Q[:, 0] * 0.25], axis=1)
    d = ell(X, (0, 0, 0.003), (0.0175, 0.0065, 0.0300))
    d = smax(d, -ell(X, (0.001, 0.0065, 0.006), (0.0112, 0.0055, 0.0195)), 0.003)
    return smin(d, ell(X, (0.006, 0.001, -0.004), (0.006, 0.005, 0.006)), 0.004)


def s01(x, a, b):
    k = np.clip((x - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


BONES = ["pelvis", "spine", "chest", "neck", "head"] + [b + s for s in ("_L", "_R") for b in ("uarm", "farm", "hand", "thigh", "shin", "foot")]


def weights(V):
    W = {b: np.zeros(len(V)) for b in BONES}
    z, sg = V[:, 2], np.where(V[:, 1] >= 0, 1.0, -1.0)
    left = V[:, 1] >= 0
    S = np.stack([np.full(len(V), J["uarm"][0]), J["uarm"][1] * sg, np.full(len(V), J["uarm"][2])], axis=1)
    a = np.stack([np.zeros(len(V)), ARM0[1] * sg, np.full(len(V), ARM0[2])], axis=1)
    q = V - S
    along = (q * a).sum(1)
    off = np.linalg.norm(q - along[:, None] * a, axis=1)
    arm = s01(along, -0.075, 0.055) * (1 - s01(off, 0.080, 0.125)) * (z > 0.80)
    fore, hand = s01(along, UA - 0.045, UA + 0.045), s01(along, UA + FA - 0.02, UA + FA + 0.02)
    leg = (1 - s01(z, J["thigh"][2] - 0.10, J["thigh"][2] + 0.07)) * (1 - arm) * s01(np.abs(V[:, 1]), 0.0, 0.03 + 0.0 * z)
    leg = np.where(z < 0.80, 1.0, leg) * np.where(arm > 0.5, 0, 1)
    shin, foot = 1 - s01(z, 0.51 - 0.055, 0.51 + 0.055), 1 - s01(z, 0.075, 0.125)
    foot = np.maximum(foot, (V[:, 0] > 0.055) * (z < 0.14))
    body_ = (1 - arm) * (1 - leg)
    up1, up2, up3, up4 = s01(z, 1.00, 1.12), s01(z, 1.13, 1.29), s01(z, 1.465, 1.535), s01(z, 1.56, 1.63)
    W["pelvis"] += body_ * (1 - up1)
    W["spine"] += body_ * up1 * (1 - up2)
    W["chest"] += body_ * up2 * (1 - up3)
    W["neck"] += body_ * up3 * (1 - up4)
    W["head"] += body_ * up4
    for s, on in (("_L", left), ("_R", ~left)):
        W["uarm" + s] += on * arm * (1 - fore)
        W["farm" + s] += on * arm * fore * (1 - hand)
        W["hand" + s] += on * arm * fore * hand
        W["thigh" + s] += on * leg * (1 - shin)
        W["shin" + s] += on * leg * shin * (1 - foot)
        W["foot" + s] += on * leg * shin * foot
    M = np.stack([W[b] for b in BONES], axis=1)
    return M / np.maximum(M.sum(1, keepdims=True), 1e-9)


if __name__ == "__main__":
    out = {}
    for who, bulk in (("A", 1.0), ("B", 1.10)):
        V, F = cut(lambda P: body(P, bulk), (-0.17, -0.70, -0.02), (0.24, 0.70, 1.67), 0.0095)
        shorts = s01(V[:, 2], 0.60, 0.61) * (1 - s01(V[:, 2], 1.045, 1.055)) * (np.abs(V[:, 1]) < 0.30)
        shoes = 1 - s01(V[:, 2], 0.115, 0.125)
        out.update({who + "_V": V, who + "_F": F, who + "_W": weights(V), who + "_cloth": np.maximum(shorts, shoes)})
        print(who, "몸", len(V))
        V, F = cut(lambda P: cap(P, (-0.0175, 0, 1.445), (-0.002, 0, 1.655), 0.0735 * bulk, 0.0600 * bulk), (-0.13, -0.11, 1.34), (0.11, 0.11, 1.74), 0.006)      # 목(살). 옷 위로 솟는다
        out.update({who + "n_V": V, who + "n_F": F, who + "n_W": weights(np.where(np.arange(3) == 1, V * 0, V))})
    V, F = cut(fist, (-0.055, -0.075, -0.062), (0.118, 0.052, 0.034), 0.0021)
    keep = V[:, 0] > -0.034
    out.update(fist_V=V, fist_F=F[keep[F].all(1)])
    print("주먹", len(V))
    V, F = cut(ear, (-0.045, 0.055, -0.055), (0.025, 0.105, 0.035), 0.0016)
    out.update(ear_V=V, ear_F=F)
    print("귀", len(V))
    np.savez_compressed("../out/parts.npz", **out)
