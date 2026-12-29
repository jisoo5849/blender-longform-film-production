# blender -b 파일 -P peek.py -- 폴더 너비 높이 표본 프레임,프레임…   (고른 장만 그린다)
import bpy, sys, os
a = sys.argv[sys.argv.index("--") + 1:]
sc = bpy.context.scene
i = sc.render.image_settings
if "media_type" in i.bl_rna.properties: i.media_type = "IMAGE"
i.file_format = "PNG"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = int(a[1]), int(a[2]), 100
sc.eevee.taa_render_samples = int(a[3])
for f in a[4].split(","):
    sc.eevee.motion_blur_steps = 16 if 27 <= int(f) <= 43 or 104 <= int(f) <= 117 else 1      # 빠른 장면은 번짐을 촘촘히
    sc.frame_set(int(f)); sc.render.filepath = os.path.join(a[0], "f%03d.png" % int(f)); bpy.ops.render.render(write_still=True)
