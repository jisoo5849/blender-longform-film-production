# -*- coding: utf-8 -*-
"""장면 짓기. 블렌더 안에서 돌린다: exec 또는 blender -b -P build.py"""
import os
import sys
import importlib

import bpy
import numpy as np
from mathutils import Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(globals().get("__file__") or bpy.context.scene.get("here", ".")))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
for m in ("common", "sdf", "face", "moves", "shot", "bl"):
    if m in sys.modules:
        importlib.reload(sys.modules[m])
import bl
import common as cm
import face as fc
import moves as mv
import shot as sh

OUT = os.path.join(HERE, "..", "out")
FR = np.arange(1, cm.N + 1)
TS = (FR - 1) / cm.FPS
WS = [float(cm.story(t)) for t in TS]
MIRROR = True                                                     # 레퍼런스처럼 주먹이 화면 오른쪽에서 왼쪽으로 들어온다
SX = -1.0 if MIRROR else 1.0
bl.FLIP = SX
LOOK = dict(A=0.50, B=0.62)                                       # 살(얼굴·주먹)
SUIT = dict(A=0.15, B=0.31)                                       # 옷. 어두워서 얼굴과 주먹이 도드라진다


def flip(p):
    return np.asarray(p, float) * (SX, 1, 1)


def flipM(M):
    """세계의 좌우를 뒤집은 행렬. 물체의 그물은 따로 (1, SX, 1) 로 뒤집어 둔다"""
    out = np.eye(4)
    out[:3, :3] = np.diag([SX, 1, 1]) @ M[:3, :3] @ np.diag([1, SX, 1])
    out[:3, 3] = flip(M[:3, 3])
    return out


def flipF(F):
    return [tuple(f)[::-1] for f in F] if MIRROR else F


def solid(name, V, F, *a, **k):
    """세계 자리로 적은 물체"""
    return bl.mesh(name, flip(V), flipF(F), *a, **k)
                                       # 때리는 사람은 조금 어두운 회색, 맞는 사람은 밝은 회색


def keys(o, path, V, frames=FR, curve=False):
    """프레임마다 값을 넣는다. V = (장수,) 또는 (장수, 갈래)"""
    V = np.asarray(V, float)
    one = V.ndim == 1
    V = V[:, None] if one else V
    ad = o.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(o.name)
    for i in range(V.shape[1]):
        fc_ = ad.action.fcurve_ensure_for_datablock(o, path, index=0 if one else i)
        k = fc_.keyframe_points
        k.add(len(frames))
        co = np.empty(2 * len(frames))
        co[0::2], co[1::2] = frames, V[:, i]
        k.foreach_set("co", co)
        k.foreach_set("interpolation", np.full(len(frames), 2 if curve else 1))       # 1 = 직선, 2 = 곡선
        if curve:
            for side in ("handle_left_type", "handle_right_type"):
                k.foreach_set(side, np.full(len(frames), 1))                          # 1 = 자동
        fc_.update()


def quats(Rs):
    Q, last = [], None
    for R in Rs:
        q = Matrix(R).to_quaternion()
        if last is not None and q.dot(last) < 0:
            q.negate()
        last = q
        Q.append(tuple(q))
    return np.array(Q)


def place(o, Ms, curve=False):
    o.rotation_mode = "QUATERNION"
    keys(o, "location", [M[:3, 3] for M in Ms], curve=curve)
    keys(o, "rotation_quaternion", quats([M[:3, :3] for M in Ms]), curve=curve)


def rest(who):
    k, R = mv.SCALE[who], {}
    for b in ("pelvis", "spine", "chest", "neck", "head"):
        R[b] = np.array(mv.J[b], float)
    for s, sg in (("_L", 1), ("_R", -1)):
        S, a = np.array([mv.J["uarm"][0], mv.J["uarm"][1] * sg, mv.J["uarm"][2]]), mv.ARM0 * (1, sg, 1)
        R["uarm" + s], R["farm" + s], R["hand" + s] = S, S + a * mv.UA, S + a * (mv.UA + mv.FA)
        R["thigh" + s], R["shin" + s], R["foot" + s] = np.array([0, 0.10 * sg, 0.94]), np.array([0, 0.10 * sg, 0.51]), np.array([0, 0.10 * sg, 0.09])
    return {b: v * k for b, v in R.items()}


def person(who, P, poses):
    """뼈대와 한 덩어리 몸"""
    k, R = mv.SCALE[who], {b: v * (1, SX, 1) for b, v in rest(who).items()}
    poses = [{b: flipM(m) for b, m in p.items()} for p in poses]
    name = {"A": "때리는 사람", "B": "맞는 사람"}[who]
    ad = bpy.data.armatures.new(name + " 뼈대")
    arm = bpy.data.objects.new(name + " 뼈대", ad)
    bl.coll("사람").objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for b, v in R.items():
        e = ad.edit_bones.new(b)
        e.head, e.tail = v, v + np.array([0, 0.08, 0])
    bpy.ops.object.mode_set(mode="OBJECT")
    Wr = np.load(os.path.join(OUT, "wear.npz"))
    V, F = Wr[who + "_V"], Wr[who + "_F"]
    o = bl.mesh(name + " 옷", V * (k, k * SX, k), flipF(F), SUIT[who], mat=bl.clay("cloth", 0.36, 0.55))
    nk = bl.mesh(name + " 목", P[who + "n_V"] * (k, k * SX, k), flipF(P[who + "n_F"]), LOOK[who])
    if who == "B":                                                 # 흰 셔츠 깃과 넥타이
        a = np.linspace(0, 2 * np.pi, 56, endpoint=False)
        rows = [(0.099, 0.108, 1.478), (0.094, 0.103, 1.512), (0.0820, 0.0890, 1.568), (0.0785, 0.0850, 1.571), (0.077, 0.084, 1.490)]
        ring = np.array([(-0.012 + rx * np.cos(q), ry * np.sin(q), z - 0.30 * rx * np.cos(q) - 0.020 * np.exp(-(((q + np.pi) % (2 * np.pi) - np.pi) / 0.42) ** 2)) for rx, ry, z in rows for q in a])
        G = [(j * 56 + i, j * 56 + (i + 1) % 56, (j + 1) * 56 + (i + 1) % 56, (j + 1) * 56 + i) for j in range(4) for i in range(56)]
        c_ = bl.mesh(name + " 셔츠 깃", (ring - mv.J["chest"]) * (k, k * SX, k), flipF(G), 0.80, mat=bl.clay("cloth", 0.36, 0.55))
        place(c_, [p["chest"] for p in poses])
    else:                                                          # 코트 자락
        sk = bl.mesh(name + " 코트 자락", flip(Wr["skirt"][0]), flipF(Wr["skirt_F"]), SUIT[who], mat=bl.clay("cloth", 0.36, 0.55))
        sk.shape_key_add(name="바탕", from_mix=False)
        K = sk.data.shape_keys
        for f_ in range(cm.N):
            q = sk.shape_key_add(name="%03d" % (f_ + 1), from_mix=False)
            q.data.foreach_set("co", flip(Wr["skirt"][f_]).astype(np.float32).ravel())
            x, v = [f_, f_ + 1, f_ + 2], [0.0, 1.0, 0.0]
            keys(K, 'key_blocks["%s"].value' % q.name, v, np.array(x))
        m = sk.modifiers.new("곱게", "SUBSURF")
        m.levels = m.render_levels = 1
        m = sk.modifiers.new("두께", "SOLIDIFY")
        m.thickness, m.offset = 0.007, 0
    names = ["pelvis", "spine", "chest", "neck", "head"] + [b + s for s in ("_L", "_R") for b in ("uarm", "farm", "hand", "thigh", "shin", "foot")]
    more = []
    if who == "B":
        for q, nm, tn in (("shirt", " 셔츠", 0.80), ("tie", " 넥타이", 0.05)):
            more.append((bl.mesh(name + nm, Wr[q + "_V"] * (k, k * SX, k), flipF(Wr[q + "_F"]), tn, mat=bl.clay("cloth", 0.36, 0.55)), Wr[q + "_W"]))
    for ob, W in [(o, Wr[who + "_W"]), (nk, P[who + "n_W"])] + more:
        for i, b in enumerate(names):
            g = ob.vertex_groups.new(name=b)
            w = np.round(W[:, i], 3)
            for q in np.unique(w[w > 0]):
                g.add([int(x) for x in np.where(w == q)[0]], float(q), "REPLACE")
        m = ob.modifiers.new("뼈대", "ARMATURE")
        m.object, m.use_deform_preserve_volume = arm, True
        ob.parent = arm
    for b, v in R.items():
        pb = arm.pose.bones[b]
        pb.rotation_mode = "QUATERNION"
        keys(arm, 'pose.bones["%s"].location' % b, [p[b][:3, 3] - v for p in poses])
        keys(arm, 'pose.bones["%s"].rotation_quaternion' % b, quats([p[b][:3, :3] for p in poses]))
    arm.hide_viewport = arm.hide_render = True
    for s, sg in (("L", 1), ("R", -1)):
        V, F = P["fist_V"] * (1, sg * SX, 1), P["fist_F"][:, ::int(sg * SX)]
        f = bl.mesh("%s 주먹 %s" % (name, {"L": "왼손", "R": "오른손"}[s]), V * k * (1.0 if who == "A" else 1.03), F, LOOK[who])
        place(f, [p["hand_" + s] for p in poses])
    return arm, o


def head(who, P, V0, F, tone):
    k = mv.SCALE[who]
    name = {"A": "때리는 사람", "B": "맞는 사람"}[who]
    o = bl.mesh(name + " 머리", V0 * (1, SX, 1), flipF(F), tone * LOOK[who] / 0.62)
    o.scale = (k, k, k)
    place(o, [flipM(mv.headc(who, w)) for w in WS])
    for sg, s in ((1, "왼"), (-1, "오른")):
        e = bl.mesh("%s %s귀" % (name, s), P["ear_V"] * (1, sg * SX, 1), P["ear_F"][:, ::int(sg * SX)], LOOK[who] * 0.97)
        e.parent = o
        y = bl.eyeball("%s %s눈" % (name, s), fc.R_EYE)
        y.location, y.parent = fc.EYE * (1, sg * SX, 1), o
        y["side"] = sg
    return o


def stage_set():
    """비 오는 밤의 도로. 길은 카메라에서 멀어지는 쪽(+Y)으로 뻗고, 두 사람은 길 한가운데"""
    dark, wet = bl.clay("dark", 0.75, 0.25), bl.clay("wet", 0.28, 0.5)
    CUBE = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) / 2
    BOX = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]

    def many(name, items, tone, mat):
        V, F = [], []
        for c, d in items:
            F += [tuple(i + len(V) * 8 for i in f) for f in BOX]
            V.append(CUBE * d + c)
        bl.mesh(name, np.concatenate(V), F, tone, "배경", False, mat)

    bl.mesh("도로", np.array([(-60, -14, 0), (60, -14, 0), (60, 190, 0), (-60, 190, 0)], float), [(0, 1, 2, 3)], 0.030, "배경", False, wet)
    many("차선", [((0, y, 0.004), (0.13, 3.0, 0.004)) for y in range(-9, 150, 8)] + [((x, 68, 0.004), (0.13, 164, 0.004)) for x in (-4.3, 4.3)], 0.34, wet)
    many("인도", [((x, 68, 0.07), (4.6, 164, 0.14)) for x in (-7.8, 7.8)], 0.050, dark)
    many("가드레일", [((x, 68, 0.62), (0.07, 164, 0.30)) for x in (-5.35, 5.35)] + [((x, y, 0.38), (0.11, 0.14, 0.76)) for x in (-5.40, 5.40) for y in range(-12, 110, 3)], 0.14, dark)
    lamps = [(x, y) for y in range(5, 130, 15) for x in (-6.1, 6.1)]
    many("가로등", [((x, y, 4.1), (0.16, 0.16, 8.2)) for x, y in lamps] + [((x - np.sign(x) * 0.95, y, 8.15), (2.0, 0.10, 0.10)) for x, y in lamps] + [((x - np.sign(x) * 1.9, y, 8.08), (0.62, 0.26, 0.13)) for x, y in lamps], 0.13, dark)
    rs = np.random.RandomState(5)
    many("먼 건물", [((s_ * rs.uniform(16, 60), rs.uniform(95, 180), 0), (rs.uniform(9, 20), rs.uniform(8, 14), rs.uniform(16, 62))) for s_ in (-1, 1) for _ in range(11)], 0.045, dark)


def lights():
    """멀리서는 뒤에서 비추는 빛이 빗줄기와 몸의 가장자리를 살리고, 얼굴 앞에서는 주먹 반대쪽 앞에서 비춘다"""
    near = cm.ease(TS, 1.72, 2.36) * (1 - cm.ease(TS, 4.36, 4.72))
    for name, loc, look, far, close, size in (
            ("뒤쪽 큰 빛(비를 비춘다)", (1.2, 5.2, 4.0), (0.1, 0.0, 1.0), 400, 260, 2.6),
            ("테두리빛(주먹 반대쪽 뒤)", (2.6, 1.3, 2.7), (0.35, -0.1, 1.45), 120, 95, 0.6),
            ("테두리빛(주먹 쪽 뒤)", (-1.5, 2.0, 3.0), (0.3, -0.1, 1.5), 90, 40, 0.7),
            ("채움빛(카메라 쪽)", (-0.2, -4.6, 2.2), (0.0, 0.0, 1.2), 150, 9, 2.2),
            ("얼굴빛(앞, 주먹 반대쪽 위)", (0.42, -1.55, 2.75), (0.36, -0.16, 1.58), 0, 21, 0.55)):
        o = bl.light(name, "AREA", loc, look, 0, size)
        keys(o.data, "energy", far + (close - far) * near)
        o.data.use_shadow = "채움빛" not in name
    sun = bl.light("번개", "SUN", (-9.0, 26.0, 22.0), (0.2, 0.0, 1.0), 0, 0.02)
    keys(sun.data, "energy", 5.5 * cm.flash(TS))
    bl.light("바닥 원", "SPOT", (0.1, 0.2, 6.0), (0.1, 0.0, 0.0), 260, 0.35, 52)
    for y in (5, 20, 35, 50):
        for x in (-4.2, 4.2):
            bl.light("가로등 불빛", "SPOT", (x, y, 7.9), (x * 0.7, y, 0), 900, 0.15, 95).data.use_shadow = False
    bl.world(0.0045)


def path(cs, cam):
    """밖에서 볼 때만 쓰는 것: 카메라 모형, 지나간 길, 0.5초마다의 점"""
    P = np.array([flip(c["eye"]) for c in cs])
    where = "카메라 길"
    d = bpy.data.curves.new("카메라가 지나간 길", "CURVE")
    d.dimensions, d.bevel_depth, d.bevel_resolution = "3D", 0.013, 2
    s = d.splines.new("POLY")
    s.points.add(len(P) - 1)
    for q, x in zip(s.points, P):
        q.co = (*x, 1)
    m = bpy.data.materials.new("길")
    m.diffuse_color = (0.95, 0.62, 0.12, 1)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.95, 0.50, 0.05, 1)
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (0.95, 0.45, 0.04, 1), 0.7
    d.materials.append(m)
    o = bpy.data.objects.new("카메라가 지나간 길", d)
    o.color = (0.95, 0.62, 0.12, 1)
    bl.coll(where).objects.link(o)
    V, F = bl.ball(12, 8)
    for i in range(0, cm.N, 12):
        e = bl.mesh("%.1f초" % (i / cm.FPS), V * 0.036, F, 0.9, where, True, m)
        e.location = P[i]
    B, G = [], []

    def add(verts, faces):
        n = sum(len(x) for x in B)
        B.append(np.array(verts, float))
        G.extend(tuple(i + n for i in f) for f in faces)

    box = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    cube = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    add(cube * (0.075, 0.085, 0.15) + (0, 0, 0.30), box)            # 몸통. 카메라는 -Z 를 본다
    add(cube * (0.016, 0.016, 0.11) + (0, 0.135, 0.30), box)        # 손잡이
    a = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    add([(0.052 * np.cos(q), 0.052 * np.sin(q), z) for z in (0.02, 0.16) for q in a], [(i, (i + 1) % 20, 20 + (i + 1) % 20, 20 + i) for i in range(20)] + [tuple(range(19, -1, -1))])      # 렌즈
    k = bl.mesh("영화 카메라 모형", np.concatenate(B), G, 0.75, where, False)
    k.parent = cam
    for x in bl.coll(where).objects:
        x.hide_render = True


def build(faces=True):
    sc = bpy.context.scene
    bl.wipe()
    sc.frame_start, sc.frame_end = 1, cm.N
    sc.render.fps = cm.FPS
    P = np.load(os.path.join(OUT, "parts.npz"))
    stage_set()
    lights()
    F, tone = fc.assemble()
    for who in "AB":
        person(who, P, [mv.body(who, w) for w in WS])
    head("A", P, fc.full(fc.shape(fc.FIGHT), fc.FIGHT), F, tone)
    hb = head("B", P, fc.full(fc.shape(fc.FIGHT), fc.FIGHT), F, tone)
    if faces and os.path.exists(os.path.join(OUT, "acting.npz")):
        import act
        sys.modules["build_ref"] = sys.modules[__name__]
        importlib.reload(act)
        act.apply(hb)
    if os.path.exists(os.path.join(OUT, "acting.npz")):
        import drops
        importlib.reload(drops)
        drops.make(sys.modules[__name__])
    import rain
    importlib.reload(rain)
    rain.make(sys.modules[__name__])
    cam = bl.camera("카메라", 30)
    cs = [sh.camera(t) for t in TS]
    place(cam, [cm.mat(np.diag([SX, 1, 1]) @ sh.matrix(c) @ np.diag([SX, 1, 1]), flip(c["eye"])) for c in cs], curve=True)
    path(cs, cam)
    keys(cam.data, "lens", [c["lens"] for c in cs])
    cam.data.dof.use_dof = True
    keys(cam.data, "dof.focus_distance", [c["focus"] for c in cs])
    keys(cam.data, "dof.aperture_fstop", [c["stop"] for c in cs])
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    e = sc.eevee
    e.taa_render_samples = 24
    e.shadow_pool_size = "1024"
    if "비" in bpy.data.objects:
        bpy.data.objects["비"].visible_shadow = False            # 빗방울 수만 개의 그림자는 보이지 않으면서 메모리만 넘친다
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    e.motion_blur_steps = 4
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    sc.view_settings.exposure = 0.35
    print("장면 완성", len(bpy.data.objects))


if __name__ == "__main__":
    build()
    if "--" in sys.argv:
        a = sys.argv[sys.argv.index("--") + 1:]
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a[0]))
