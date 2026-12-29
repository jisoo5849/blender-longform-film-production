# -*- coding: utf-8 -*-
"""맞는 순간 튀는 땀과 침. 이야기 시각으로 날아가서 슬로모션에서는 떠 있는 것처럼 보인다"""
import os

import bpy
import numpy as np

import bl
import common as cm
import face as fc
import moves as mv

GROUPS = [                                                       # (개수, 튀는 때, 얼굴에서 나오는 자리, 빠르기, 바깥으로, 크기)
    dict(n=40, at=(0.0015, 0.012), lon=(-28, 30), lat=(-40, -22), v=(2.5, 7.0), out=(0.4, 2.4), r=(0.0010, 0.0030)),      # 입
    dict(n=36, at=(0.002, 0.018), lon=(10, 70), lat=(-30, 40), v=(1.8, 5.5), out=(0.8, 3.0), r=(0.0010, 0.0026)),       # 반대쪽 볼과 이마
    dict(n=44, at=(0.001, 0.014), lon=(-78, -36), lat=(-34, 14), v=(-1.2, 1.6), out=(1.2, 3.6), r=(0.0009, 0.0022)),     # 주먹 둘레
    dict(n=26, at=(0.020, 0.060), lon=(-60, 60), lat=(30, 74), v=(-1.0, 1.5), out=(0.8, 2.6), r=(0.0010, 0.0024)),       # 머리카락
]


def make(B, seed=7):
    rs = np.random.RandomState(seed)
    P = np.load(os.path.join(B.OUT, "acting.npz"))["P"]
    k = mv.SCALE["B"]
    H0 = mv.headc("B", 0.0)
    D = H0[:3, :3].T @ np.array([np.cos(np.radians(-38)), np.sin(np.radians(-38)), 0.0])      # 주먹이 나아가는 쪽(머리 기준)
    V0, F0 = bl.ball(8, 6)
    items = []
    fr = np.array([cm.story(t) for t in B.TS])
    for g in GROUPS:
        for _ in range(g["n"]):
            s = rs.uniform(*g["at"])
            lon, lat = rs.uniform(*g["lon"]), rs.uniform(*g["lat"])
            i = int(np.argmin((fc.LONV - lon) ** 2 + (fc.LATV - lat) ** 2))
            f = int(np.clip(np.searchsorted(fr, s), 0, len(fr) - 1))
            H, H2 = mv.headc("B", s), mv.headc("B", s + 0.002)
            p = H[:3, :3] @ (P[f][i] * k) + H[:3, 3]
            p2 = H2[:3, :3] @ (P[f][i] * k) + H2[:3, 3]
            n = H[:3, :3] @ fc.dirs(lon, lat)
            v = (p2 - p) / 0.002 * 0.75 + H0[:3, :3] @ D * rs.uniform(*g["v"]) + n * rs.uniform(*g["out"]) + rs.normal(0, 0.55, 3)
            items.append((s, p + n * 0.002, v, rs.uniform(*g["r"]) * (1.6 if rs.rand() < 0.10 else 1.0)))
    rs2 = np.random.RandomState(seed + 1)                          # 빗속을 가르는 주먹과 소매에서 흩어지는 물
    pv = np.load(os.path.join(B.OUT, "parts.npz"))["fist_V"] * (1, mv.SG, 1)
    for _ in range(90):
        s = rs2.uniform(-0.10, 0.004)
        G, G2 = mv.body("A", s)["hand_" + mv.HS], mv.body("A", s + 0.002)["hand_" + mv.HS]
        q = pv[rs2.randint(len(pv))] if rs2.rand() < 0.6 else np.array([-rs2.uniform(0.02, 0.20), *(rs2.normal(0, 1, 2) * 0.03)])
        p, p2 = G[:3, :3] @ q + G[:3, 3], G2[:3, :3] @ q + G2[:3, 3]
        v = (p2 - p) / 0.002 * rs2.uniform(0.35, 0.85) + rs2.normal(0, 0.7, 3) + np.array([0, 0, 0.5])
        items.append((s, p, v, rs2.uniform(0.0008, 0.0022)))
    W = []
    for w in fr:
        A = []
        for s, p, v, r in items:
            a = w - s
            if a <= 0:
                A.append(np.repeat((H0[:3, 3])[None], len(V0), 0))
                continue
            tau = 0.32
            q = p + v * tau * (1 - np.exp(-a / tau)) + np.array([0, 0, -4.9 * a * a])
            u = v * np.exp(-a / tau) + np.array([0, 0, -9.8 * a])
            sp = np.linalg.norm(u)
            st = 1 + min(sp * 0.12, 0.8) * np.exp(-a / 0.035)          # 갓 튄 방울은 길쭉하다가 둥글어진다
            grow = min(1.0, a / 0.0025)
            R = cm.frame(v, (0, 0, 1) if abs(v[2]) < 0.9 * np.linalg.norm(v) else (1, 0, 0))      # 튄 쪽 그대로(장마다 돌면 번짐이 깨진다)
            q[2] = max(q[2], r)
            A.append((V0 * (st, 1 / np.sqrt(st), 1 / np.sqrt(st)) * r * grow) @ R.T + q)
        W.append(np.concatenate(A))
    F = [tuple(i + len(V0) * j for i in f) for j in range(len(items)) for f in F0]
    first = max(int(np.searchsorted(fr, -0.10)) - 1, 0)
    for q in range(len(W)):
        W[q] = B.flip(W[q])
    o = bl.mesh("물방울", W[first], B.flipF(F), 0.80, "사람", True, bl.clay("rain", 0.12, 0.7))
    o.shape_key_add(name="바탕", from_mix=False)
    K = o.data.shape_keys
    for f in range(first + 1, len(W)):
        sk = o.shape_key_add(name="%03d" % (f + 1), from_mix=False)
        sk.data.foreach_set("co", W[f].astype(np.float32).ravel())
        x, v = [f, f + 1, f + 2], [0.0, 1.0, 0.0]
        if f == len(W) - 1:
            x, v = x[:2], v[:2]
        B.keys(K, 'key_blocks["%s"].value' % sk.name, v, np.array(x))
    o.hide_render = o.hide_viewport = False
    B.keys(o, "hide_render", [1.0, 0.0], np.array([1, first + 1]))
    B.keys(o, "hide_viewport", [1.0, 0.0], np.array([1, first + 1]))
    print("땀방울", len(items))
