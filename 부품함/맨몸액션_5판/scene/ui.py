# -*- coding: utf-8 -*-
"""블렌더 화면: 왼쪽은 카메라가 보는 화면, 오른쪽은 밖에서 본 촬영 모습"""
import bpy
from mathutils import Vector


def setup():
    win = bpy.context.window_manager.windows[0]
    scr = win.screen
    views = [a for a in scr.areas if a.type == "VIEW_3D"]
    if len(views) == 1:
        a = views[0]
        rg = next(r for r in a.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win, screen=scr, area=a, region=rg):
            bpy.ops.screen.area_split(direction="VERTICAL", factor=0.6)
    bpy.app.timers.register(lambda: _later(), first_interval=0.4)


def _hide(space, name):
    """이 화면에서만 그 모음을 감춘다"""
    vl = bpy.context.view_layer
    space.use_local_collections = True
    win = bpy.context.window_manager.windows[0]
    scr = win.screen
    area = next(a for a in scr.areas for q in a.spaces if q == space)
    rg = next(r for r in area.regions if r.type == "WINDOW")
    names = [c.name for c in vl.layer_collection.children]
    with bpy.context.temp_override(window=win, screen=scr, area=area, region=rg, space_data=space):
        bpy.ops.object.hide_collection(collection_index=names.index(name) + 1, toggle=True, extend=True)


def _later():
    win = bpy.context.window_manager.windows[0]
    scr = win.screen
    V = sorted([a for a in scr.areas if a.type == "VIEW_3D"], key=lambda a: a.x)
    L, R = V[0].spaces.active, V[-1].spaces.active
    for q in (L, R):
        q.show_gizmo, q.show_region_ui, q.show_region_toolbar, q.show_region_tool_header = False, False, False, False
        q.use_local_collections = False                            # 새로 지으면 모음도 새것이라 처음부터 다시 감춘다
        _hide(q, "카메라 길" if q == L else "빛")
    L.region_3d.view_perspective, L.shading.type, L.overlay.show_overlays = "CAMERA", "RENDERED", True
    R.region_3d.view_perspective, R.shading.type, R.overlay.show_overlays = "PERSP", "SOLID", True
    sh, o = R.shading, R.overlay
    sh.light, sh.color_type, sh.background_type, sh.background_color = "STUDIO", "VERTEX", "VIEWPORT", (0.012, 0.013, 0.015)
    sh.show_object_outline, sh.show_cavity, sh.show_specular_highlight = True, True, False
    o.show_floor = o.show_axis_x = o.show_axis_y = o.show_relationship_lines = o.show_bones = o.show_cursor = o.show_outline_selected = False
    for q in (L.overlay, o):
        for k in ("show_text", "show_floor", "show_ortho_grid", "show_axis_x", "show_axis_y", "show_axis_z", "show_cursor", "show_bones", "show_relationship_lines", "show_outline_selected", "show_object_origins", "show_motion_paths", "show_annotation"):
            if hasattr(q, k):
                setattr(q, k, False)
    L.overlay.show_extras = False
    c = bpy.context.scene.camera.data
    c.show_passepartout, c.passepartout_alpha = True, 1.0          # 화면 밖은 까맣게
    eye, look = Vector((4.0, -6.3, 3.2)), Vector((-0.10, -1.7, 0.80))
    d = look - eye
    r3 = R.region_3d
    r3.view_rotation, r3.view_location, r3.view_distance, R.lens = d.to_track_quat("-Z", "Y"), look, d.length, 42
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    a = V[0]
    rg = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win, screen=scr, area=a, region=rg):
        bpy.ops.view3d.view_center_camera()
    bpy.context.scene.sync_mode = "FRAME_DROP"
    return None
