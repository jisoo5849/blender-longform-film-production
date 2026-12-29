# blender -b 장면.blend -P render.py -- 폴더 갈래 갈래수 [outside]     나눠 그리기(갈래마다 한 창)
import bpy, sys, os
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
d, k, n, out = os.path.abspath(a[0]), int(a[1]), int(a[2]), len(a) > 3
sc = bpy.context.scene
i = sc.render.image_settings
if "media_type" in i.bl_rna.properties: i.media_type = "IMAGE"
i.file_format = "PNG"; i.compression = 15
sc.render.resolution_percentage = 100
if out:                                                    # 밖에서 본 촬영 모습(단색 보기)
    for o in bpy.data.collections["카메라 길"].objects: o.hide_render = False
    c = bpy.data.objects.new("밖", bpy.data.cameras.new("밖")); sc.collection.objects.link(c)
    c.location = (3.6, -8.2, 3.9); c.data.lens = 38
    c.rotation_euler = (Vector((-0.62, -2.2, 0.60)) - c.location).to_track_quat("-Z", "Y").to_euler(); sc.camera = c
    sc.render.engine = "BLENDER_WORKBENCH"; sc.render.use_motion_blur = False
    sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.view_settings.exposure = 0
    s = sc.display.shading; s.light, s.color_type, s.show_cavity, s.show_object_outline, s.show_specular_highlight = "STUDIO", "VERTEX", True, True, False
    sc.world.color = (0.012, 0.013, 0.016); sc.display.render_aa = "16"
    sc.render.resolution_x, sc.render.resolution_y = 960, 600
else:
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
for f in range(1 + k, 121, n):
    p = os.path.join(d, "%04d.png" % f)
    if os.path.exists(p) and os.path.getsize(p) > 10000 and os.path.getmtime(p) > os.path.getmtime(bpy.data.filepath): continue      # 이 장면으로 이미 그린 장은 건너뛴다
    if not out:
        # 카메라가 빠른 구간은 번짐을 촘촘히: 16단계
        sc.eevee.motion_blur_steps, sc.eevee.taa_render_samples = (16, 32) if 104 <= f <= 118 else (16, 32) if 14 <= f <= 27 or 40 <= f <= 55 else (1, 48)
    sc.frame_set(f); sc.render.filepath = os.path.join(d, "%04d.png" % f); bpy.ops.render.render(write_still=True)
