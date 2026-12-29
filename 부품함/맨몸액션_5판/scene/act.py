# -*- coding: utf-8 -*-
"""계산해 둔 얼굴(out/acting.npz)을 블렌더의 모양 키로 넣는다"""
import os

import bpy
import numpy as np


def apply(o):
    import build_ref as B
    D = np.load(os.path.join(B.OUT, "acting.npz"))
    P = D["P"] * np.array([1, B.SX, 1], np.float32)
    n = len(o.data.vertices)
    if P.shape[1] != n:
        raise SystemExit("얼굴 점 수가 다릅니다: %d / %d" % (P.shape[1], n))
    o.shape_key_add(name="바탕", from_mix=False)
    prev, runs = None, []
    for f in range(len(P)):                                        # 앞 장과 같으면 새로 만들지 않는다
        if prev is not None and np.abs(P[f] - P[prev]).max() < 2e-5:
            runs[-1][1] = f
            continue
        runs.append([f, f])
        prev = f
    K = o.data.shape_keys
    for a, b in runs:
        k = o.shape_key_add(name="%03d" % (a + 1), from_mix=False)
        k.data.foreach_set("co", P[a].astype(np.float32).ravel())
        fr, v = [], []
        for f, x in ((a, 0.0 if a > 0 else 1.0), (a + 1, 1.0), (b + 1, 1.0), (b + 2, 0.0)):
            if not fr or f > fr[-1]:
                fr.append(f)
                v.append(x)
            else:
                v[-1] = x
        B.keys(K, 'key_blocks["%s"].value' % k.name, v, np.array(fr))
    g = np.radians(D["gaze"])
    for e in o.children:
        if "side" in e:
            e.rotation_mode = "XYZ"
            B.keys(e, "rotation_euler", np.stack([0 * g[:, 0], g[:, 1], g[:, 0] * B.SX], axis=1))
    print("모양 키", len(runs))
