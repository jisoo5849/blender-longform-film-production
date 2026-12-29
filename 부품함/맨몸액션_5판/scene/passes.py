# blender -b 장면.blend -P passes.py -- 폴더 무엇 갈래 갈래수 [프레임,…]
# 무엇: depth(깊이 16비트) · who(사람 자리: 빨강=맞는 사람 초록=때리는 사람 파랑=하늘) · rain(비와 물방울만, 까만 바탕) · bolt(번개 빛만)
import bpy, sys, os
import numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
d, what, k, n = os.path.abspath(a[0]), a[1], int(a[2]), int(a[3])
fr = [int(x) for x in a[4].split(",")] if len(a) > 4 else list(range(1, 121))
sc = bpy.context.scene
os.makedirs(d, exist_ok=True)
i = sc.render.image_settings
i.media_type = "IMAGE"
sc.render.resolution_percentage = 100
W, H = (1280, 704)
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.use_motion_blur = False
cam = sc.camera
cam.data.dof.use_dof = False
rainy = [o for o in bpy.data.objects if o.name in ("비", "물방울")]


def flat(name, rgb):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = (*rgb, 1)
    o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs[0])
    return m


def world(v):
    b = next(x for x in sc.world.node_tree.nodes if x.type == "BACKGROUND"); b.inputs[0].default_value = (*v, 1); b.inputs[1].default_value = 1


if what == "depth":                                        # 카메라에서의 거리 1/z 를 밝기로
    for o in rainy: o.hide_render = True
    m = bpy.data.materials.new("깊이"); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    g = nt.nodes.new("ShaderNodeCameraData"); q = nt.nodes.new("ShaderNodeMath"); q.operation = "DIVIDE"; q.inputs[0].default_value = 0.4
    nt.links.new(g.outputs["View Z Depth"], q.inputs[1])
    e = nt.nodes.new("ShaderNodeEmission"); nt.links.new(q.outputs[0], e.inputs[0]); o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs[0])
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.clear(); o.data.materials.append(m)
    world((0, 0, 0))
    i.file_format, i.color_mode, i.color_depth = "OPEN_EXR", "RGB", "32"
    sc.eevee.taa_render_samples = 8
elif what == "who":
    for o in rainy: o.hide_render = True
    M = dict(B=flat("b", (1, 0, 0)), A=flat("a", (0, 1, 0)), Z=flat("z", (0, 0, 0)))
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.clear(); o.data.materials.append(M["B" if "맞는" in o.name else "A" if "때리는" in o.name else "Z"])
    world((0, 0, 1))
    i.file_format, i.color_mode, i.color_depth = "PNG", "RGB", "8"
    sc.eevee.taa_render_samples = 8
elif what == "rain":                                       # 비와 물방울: 다른 것은 까맣게 가리기만 한다
    K = flat("k", (0, 0, 0))
    for o in bpy.data.objects:
        if o.type == "MESH" and o not in rainy:
            o.data.materials.clear(); o.data.materials.append(K)
    world((0, 0, 0))
    cam.data.dof.use_dof = True
    sc.render.use_motion_blur = True
    i.file_format, i.color_mode, i.color_depth = "PNG", "RGB", "16"
elif what == "bolt":                                       # 번개만 켰을 때의 빛(흰 석고)
    for o in rainy: o.hide_render = True
    w = bpy.data.materials.new("석고"); w.use_nodes = True
    b = next(x for x in w.node_tree.nodes if x.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1); b.inputs["Roughness"].default_value = 0.45
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.clear(); o.data.materials.append(w)
        if o.type == "LIGHT":
            o.data.animation_data_clear(); o.data.energy = 3.0 if o.name == "번개" else 0
    world((0, 0, 0))
    i.file_format, i.color_mode, i.color_depth = "PNG", "RGB", "16"
    sc.eevee.taa_render_samples = 24
if what in ("depth", "who", "bolt", "rain"):
    sc.view_settings.view_transform = "Raw" if what != "rain" else "Standard"
    sc.view_settings.look = "None"; sc.view_settings.exposure = 0; sc.view_settings.gamma = 1
for f in fr[k::n]:
    if what == "rain":
        fast = f <= 44 or f >= 103
        sc.eevee.motion_blur_steps, sc.eevee.taa_render_samples = (16, 32) if fast else (1, 48)
    sc.frame_set(f)
    sc.render.filepath = os.path.join(d, "%04d" % f)
    bpy.ops.render.render(write_still=True)
