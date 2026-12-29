# -*- coding: utf-8 -*-
"""블렌더에서 물체·재질·키를 만드는 짧은 도구"""
import bpy
import numpy as np


def coll(name):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def clay(name="clay", rough=0.62, spec=0.35):
    """물체마다 정한 회색(tone)으로만 보이는 재질"""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "tone"
    nt.links.new(a.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = spec
    return m


def mesh(name, V, F, tone=0.6, where="사람", smooth=True, mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in V], [], [tuple(int(i) for i in f) for f in F])
    me.update()
    t = np.broadcast_to(np.asarray(tone, np.float32), (len(V),))
    at = me.color_attributes.new("tone", "FLOAT_COLOR", "POINT")
    c = np.ones((len(V), 4), np.float32)
    c[:, :3] = t[:, None]
    at.data.foreach_set("color", c.ravel())
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.materials.append(mat or clay())
    o = bpy.data.objects.new(name, me)
    coll(where).objects.link(o)
    return o


def ball(n=24, m=14):
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, n, endpoint=False), np.linspace(0, np.pi, m))
    V = np.stack([np.cos(v), np.sin(v) * np.cos(u), np.sin(v) * np.sin(u)], axis=-1).reshape(-1, 3)      # 극이 +X
    F = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]
    return V, F


def eyeball(name, r, where="사람"):
    V, F = ball(40, 40)
    a = np.degrees(np.arccos(np.clip(V[:, 0], -1, 1)))
    t = np.where(a < 11.5, 0.012, np.where(a < 27, 0.13, 0.90))
    return mesh(name, V * r, F, t, where, mat=clay("eye", 0.18, 0.6))


FLIP = 1.0                                                        # -1 이면 좌우를 뒤집어 놓는다(build 가 정한다)


def light(name, kind, loc, look, power, size=1.0, spot=60, where="빛"):
    loc, look = (loc[0] * FLIP, loc[1], loc[2]), (look[0] * FLIP, look[1], look[2])
    from mathutils import Vector
    d = bpy.data.lights.new(name, kind)
    d.energy = power
    if kind == "AREA":
        d.size = size
    elif kind == "SPOT":
        d.spot_size, d.spot_blend, d.shadow_soft_size = np.radians(spot), 0.6, size
    else:
        d.shadow_soft_size = size
    o = bpy.data.objects.new(name, d)
    o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    coll(where).objects.link(o)
    return o


def world(v=0.004):
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("어둠")
    sc.world = w
    w.use_nodes = True
    b = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
    b.inputs[0].default_value, b.inputs[1].default_value = (1, 1, 1, 1), v


def camera(name, lens=50):
    d = bpy.data.cameras.new(name)
    d.lens, d.clip_start = lens, 0.02
    o = bpy.data.objects.new(name, d)
    coll("카메라").objects.link(o)
    return o


def aim(o, loc, look):
    from mathutils import Vector
    o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def picture(path, w=1280, h=720, samples=16):
    sc = bpy.context.scene
    i = sc.render.image_settings
    if "media_type" in i.bl_rna.properties:
        i.media_type = "IMAGE"
    i.file_format = "PNG"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.eevee.taa_render_samples = samples
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def wipe():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for d in (bpy.data.meshes, bpy.data.armatures, bpy.data.lights, bpy.data.cameras, bpy.data.materials, bpy.data.actions, bpy.data.curves, bpy.data.shape_keys):
        for x in list(d):
            try:
                d.remove(x)
            except Exception:
                pass
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
