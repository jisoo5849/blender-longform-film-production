# -*- coding: utf-8 -*-
"""진짜 Blender 창을 띄워 BLOCKOUT 을 보여 주고, 그 화면을 웹앱의 노드로 내보낸다. 왼쪽은 카메라가 찍는 화면, 오른쪽은 밖에서 본 모습.
  blender --factory-startup --window-geometry 60 60 1400 820 -P blender_live.py -- <작품 폴더> <포트> <비밀 낱말>
BLOCKOUT 을 다시 지으면 저절로 새 장면을 연다. 여기에서 손으로 옮긴 것은 저장되지 않는다(카메라 각도만 웹앱으로 가져갈 수 있다)."""
import http.server
import json
import math
import os
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse

import bpy
from mathutils import Quaternion, Vector

ROOT, PORT, KEY = sys.argv[sys.argv.index("--") + 1:][:3]
AT = {"blend": os.path.join(ROOT, "out", "scene.blend"), "shots": os.path.join(ROOT, "scene", "shots.json")}
PIC = os.path.join(tempfile.gettempdir(), "blockout_live_%s.png" % PORT)
S = {"seen": 0.0, "png": b"", "n": 0, "todo": [], "answer": {}, "sid": "", "at": 0.0, "laid": False, "view": "both", "last": 0.0, "error": "", "alone": time.time()}
NEW = threading.Condition()


class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json", **head):
        self.send_response(200)
        for k, v in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "no-store", **head}.items():
            self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        if q.get("k") != KEY:
            return self.send_error(403)
        S["seen"] = S["alone"] = time.time()
        if self.path.startswith("/view"):                              # 새 그림이 나올 때까지 잠깐 기다렸다가 준다
            with NEW:
                NEW.wait_for(lambda: S["png"] and S["n"] > int(q.get("after") or -1), timeout=2.5)
            return self.send(S["png"], "image/png", X_N=S["n"])
        self.send(json.dumps({k: S[k] for k in ("n", "sid", "view", "error", "answer")}).encode())

    def do_POST(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        if q.get("k") != KEY:
            return self.send_error(403)
        S["alone"] = time.time()
        S["todo"].append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"))
        self.send(b"{}")


def window():
    return bpy.context.window_manager.windows[0]


def areas():
    return sorted([a for a in window().screen.areas if a.type == "VIEW_3D"], key=lambda a: a.x)


def inside(a):
    return next(r for r in a.regions if r.type == "WINDOW")


def layout():
    """화면을 둘로 나누고 단순하게"""
    win, V = window(), areas()
    if len(V) == 1:
        with bpy.context.temp_override(window=win, screen=win.screen, area=V[0], region=inside(V[0])):
            bpy.ops.screen.area_split(direction="VERTICAL", factor=0.58)
        return False
    for i, a in enumerate(V[:2]):
        s = a.spaces.active
        s.show_region_toolbar = s.show_region_ui = False
        o, sh = s.overlay, s.shading
        for k in ("show_floor", "show_axis_x", "show_axis_y", "show_cursor", "show_relationship_lines", "show_bones", "show_object_origins", "show_motion_paths", "show_text"):
            if hasattr(o, k):
                setattr(o, k, False)
        sh.type, sh.light, sh.color_type, sh.background_type, sh.background_color = "SOLID", "STUDIO", "OBJECT", "VIEWPORT", (0.012, 0.013, 0.015)
        sh.show_cavity, sh.show_object_outline, sh.show_specular_highlight = True, False, False
        if i == 0:
            s.region_3d.view_perspective, o.show_extras = "CAMERA", False
        else:
            s.region_3d.view_perspective, o.show_extras, s.lens = "PERSP", True, 42
    c = bpy.context.scene.camera
    if c:
        c.data.show_passepartout, c.data.passepartout_alpha = True, 1.0
    with bpy.context.temp_override(window=win, screen=win.screen, area=V[0], region=inside(V[0])):
        bpy.ops.view3d.view_center_camera()
    return True


def outside(sid):
    """오른쪽: 사람들과 카메라가 함께 보이는 자리로"""
    sc, P = bpy.context.scene, []
    for o in sc.objects:
        if o.get("joint") == "root" and not o.hide_get():
            P.append(o.matrix_world.translation.copy())
    cam = sc.camera.matrix_world.translation.copy() if sc.camera else Vector((0, -5, 1.6))
    mid = sum(P, Vector()) / len(P) if P else Vector()
    look = mid.lerp(cam, 0.42)
    look.z = 0.9
    far = max(3.0, (cam - mid).length)
    d = Vector((cam.x - mid.x, cam.y - mid.y, 0))
    d = d.normalized() if d.length > 0.1 else Vector((0, -1, 0))
    side = Vector((-d.y, d.x, 0))
    eye = look + (side * 0.95 + d * 0.3 + Vector((0, 0, 0.5))) * far * 0.92
    v = look - eye
    r = areas()[-1].spaces.active.region_3d
    r.view_perspective, r.view_rotation, r.view_location, r.view_distance = "PERSP", v.to_track_quat("-Z", "Y"), look, v.length


def shot(sid):
    T = json.load(open(AT["shots"], encoding="utf-8"))
    f = 1
    for s in T["shots"]:
        n = int(s["sec"] * T["fps"])
        if s["id"] == sid or not sid:
            return s["id"], f, f + n
        f += n + 1
    return "", 1, bpy.context.scene.frame_end


def show(sid):
    sc = bpy.context.scene
    sid, a, b = shot(sid)
    sc.use_preview_range, sc.frame_preview_start, sc.frame_preview_end = True, a, b
    S["sid"] = sid
    sc.frame_set(a)
    m = max((m for m in sc.timeline_markers if m.camera and m.frame <= a), key=lambda m: m.frame, default=None)
    if m:
        sc.camera = m.camera
    outside(sid)


def play(on):
    if bool(window().screen.is_animation_playing) != on:
        with bpy.context.temp_override(window=window(), screen=window().screen):
            bpy.ops.screen.animation_play()


def here():
    """오른쪽에서 지금 보는 각도 → 카메라 값(자리, 보는 곳, 렌즈)"""
    a = areas()[-1]
    s = a.spaces.active
    r, w = s.region_3d, inside(a)
    eye = r.view_matrix.inverted().translation
    look = r.view_location.copy()
    look = eye + (look - eye).normalized() * max(1.0, (look - eye).length)
    lens = s.lens / 2 * min(1.0, w.width / w.height)                  # 화면의 50 mm 는 카메라의 25 mm 와 같은 넓이를 담는다
    return {"eye": [round(x, 2) for x in eye], "look": [round(x, 2) for x in look], "lens": round(max(14, min(135, lens)))}


def do(c):
    k, sc = c.get("do"), bpy.context.scene
    if k == "show":
        if c.get("root"):                                            # 다른 작품으로
            new = os.path.join(c["root"], "out", "scene.blend")
            if new != AT["blend"]:
                AT.update(blend=new, shots=os.path.join(c["root"], "scene", "shots.json"))
                S.update(at=0.0, sid=c.get("sid", ""))
                return
        show(c.get("sid", ""))
        play(bool(c.get("play", True)))
    elif k in ("play", "stop"):
        play(k == "play")
    elif k == "at":
        play(False)
        a, b = sc.frame_preview_start, sc.frame_preview_end
        sc.frame_set(round(a + (b - a) * float(c.get("u", 0))))
    elif k == "orbit":
        r = areas()[-1].spaces.active.region_3d
        r.view_rotation = Quaternion((0, 0, 1), -float(c.get("dx", 0)) * 0.008) @ r.view_rotation @ Quaternion((1, 0, 0), -float(c.get("dy", 0)) * 0.008)
    elif k == "zoom":
        r = areas()[-1].spaces.active.region_3d
        r.view_distance = max(0.8, min(80, r.view_distance * math.exp(float(c.get("d", 0)) * 0.0015)))
    elif k == "outside":
        outside(S["sid"])
    elif k == "here":
        S["answer"] = dict(here(), id=c.get("id"))
    elif k == "quit":
        bpy.ops.wm.quit_blender()


def snap():
    win = window()
    with bpy.context.temp_override(window=win, screen=win.screen):
        bpy.ops.screen.screenshot(filepath=PIC)
    with open(PIC, "rb") as f:
        b = f.read()
    with NEW:
        S["png"], S["n"] = b, S["n"] + 1
        NEW.notify_all()


def tick():
    try:
        at = os.path.getmtime(AT["blend"]) if os.path.exists(AT["blend"]) else 0
        if at and at != S["at"] and time.time() - at > 0.4:
            play(False)
            S["at"], S["laid"] = at, False
            bpy.ops.wm.open_mainfile(filepath=AT["blend"], load_ui=False)
            return 0.3
        if at and not S["laid"]:
            S["laid"] = layout()
            if S["laid"]:
                show(S["sid"])
                play(True)
            return 0.2
        while S["todo"]:
            do(S["todo"].pop(0))
        if time.time() - S["seen"] < 3 and time.time() - S["last"] > 0.14:      # 보는 사람이 있을 때만 화면을 내보낸다
            S["last"] = time.time()
            snap()
        S["error"] = ""
    except Exception:                                                # noqa: BLE001  창이 닫히거나 장면을 여는 틈의 오류는 다음에 다시
        S["error"] = traceback.format_exc()[-300:]
        return 0.5
    return 0.05


p = bpy.context.preferences
p.view.show_splash = False
try:
    p.view.language = "ko_KR"
    p.view.use_translate_interface = p.view.use_translate_tooltips = True
except (TypeError, AttributeError):
    pass
p.filepaths.use_auto_save_temporary_files = False
server = http.server.ThreadingHTTPServer(("127.0.0.1", int(PORT)), Web)
threading.Thread(target=server.serve_forever, daemon=True).start()
bpy.app.timers.register(tick, first_interval=0.6, persistent=True)
