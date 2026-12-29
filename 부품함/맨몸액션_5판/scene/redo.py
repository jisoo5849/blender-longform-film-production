# blender -b 장면.blend -P redo.py -- 폴더 번짐단계 표본 장,장…    고른 장만 곱게 다시 그린다
import bpy, sys, os
a = sys.argv[sys.argv.index("--") + 1:]
d = os.path.abspath(a[0]); os.makedirs(d, exist_ok=True)
sc = bpy.context.scene; i = sc.render.image_settings
if "media_type" in i.bl_rna.properties: i.media_type = "IMAGE"
i.file_format = "PNG"; i.compression = 15
sc.render.resolution_percentage = 100; sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.eevee.motion_blur_steps, sc.eevee.taa_render_samples = int(a[1]), int(a[2])
for f in [int(x) for x in a[3].split(",")]:
    sc.frame_set(f); sc.render.filepath = os.path.join(d, "%04d.png" % f); bpy.ops.render.render(write_still=True)
