# -*- coding: utf-8 -*-
"""이 컴퓨터에 켜져 있는 실제 Blender. 작업은 거기에서 하고, 웹앱은 그 창을 그대로 비춘다.
창은 밖에서 찍기만 한다(Blender 안에 아무것도 넣지 않아서 작업을 느리게 하거나 바꾸지 않는다). 재생·멈춤과 '저장 안 한 것까지 가져오기'는 Blender 에 MCP for Blender 가 켜져 있을 때만 된다.
Windows 에서만 된다. 다른 운영체제에서는 every() 가 빈 목록이다."""
import ctypes
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import zlib

from PIL import Image

import link

MCP = int(os.environ.get("BLENDER_PORT", 9876))                     # MCP for Blender 가 기다리는 자리
SEE = {"hwnd": 0, "pid": "", "sid": "", "src": ""}                 # 지금 비추는 창과, 어느 작품의 어느 화면 것인지
SHOT = {"n": 0, "at": 0.0, "crc": 0, "im": None, "jpg": {}, "new": 0.0}      # 마지막으로 찍은 것. new = 마지막으로 달라진 때
TOLD = {"at": 0.0, "x": {}}                                        # MCP 가 알려 준 것(재생 중인지, 카메라 화면이 창의 어디인지)
LOCK = threading.Lock()
WIN = os.name == "nt"
if WIN:
    from ctypes import wintypes as wt
    U, G, K = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
    for f, back, args in ((U.GetDC, wt.HDC, [wt.HWND]), (U.ReleaseDC, ctypes.c_int, [wt.HWND, wt.HDC]), (U.PrintWindow, wt.BOOL, [wt.HWND, wt.HDC, wt.UINT]), (G.CreateCompatibleDC, wt.HDC, [wt.HDC]), (G.CreateCompatibleBitmap, wt.HBITMAP, [wt.HDC, ctypes.c_int, ctypes.c_int]),
                          (G.SelectObject, wt.HGDIOBJ, [wt.HDC, wt.HGDIOBJ]), (G.DeleteObject, wt.BOOL, [wt.HGDIOBJ]), (G.DeleteDC, wt.BOOL, [wt.HDC]), (G.GetDIBits, ctypes.c_int, [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]),
                          (K.OpenProcess, wt.HANDLE, [wt.DWORD, wt.BOOL, wt.DWORD]), (K.CloseHandle, wt.BOOL, [wt.HANDLE]), (K.QueryFullProcessImageNameW, wt.BOOL, [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.c_void_p]), (U.GetForegroundWindow, wt.HWND, [])):
        f.restype, f.argtypes = back, args

    class Head(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("w", wt.LONG), ("h", wt.LONG), ("planes", wt.WORD), ("bits", wt.WORD), ("pack", wt.DWORD), ("bytes", wt.DWORD), ("x", wt.LONG), ("y", wt.LONG), ("used", wt.DWORD), ("must", wt.DWORD)]


def sharp():
    """창의 크기를 실제 점 수로 읽는다(화면 배율이 150% 여도 흐려지지 않게). 부르는 실마다 정해야 한다"""
    try:
        U.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        pass


def program(pid):
    h = K.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    b, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
    ok = K.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n))
    K.CloseHandle(h)
    return os.path.basename(b.value).lower() if ok else ""


def read_title(t):
    """창의 제목 → (파일의 자리, 저장 안 한 것이 있는가). 예: '* 장면 [C:\\일\\장면.blend] — Blender 5.3.0' """
    m = re.search(r"\[(.+\.blend)\]", t, re.I)
    return m[1] if m else "", t.lstrip().startswith("*") or bool(re.match(r"Blender\*", t))


def every():
    """켜져 있는 Blender 창들 → [{hwnd, pid, file, name, dirty, min, w, h}]. 큰 창부터(환경 설정 같은 작은 창은 뒤로)"""
    if not WIN:
        return []
    sharp()
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        if U.IsWindowVisible(h):
            p = wt.DWORD()
            U.GetWindowThreadProcessId(h, ctypes.byref(p))
            if program(p.value) == "blender.exe":
                t, c = ctypes.create_unicode_buffer(1200), ctypes.create_unicode_buffer(80)
                U.GetWindowTextW(h, t, 1200)
                U.GetClassNameW(h, c, 80)
                r = wt.RECT()
                U.GetClientRect(h, ctypes.byref(r))
                if c.value != "ConsoleWindowClass" and "blender" in t.value.lower():
                    f, dirty = read_title(t.value)
                    out.append({"hwnd": h, "pid": p.value, "file": f, "name": os.path.basename(f) or "저장하지 않은 새 파일", "dirty": dirty, "min": bool(U.IsIconic(h)), "w": r.right, "h": r.bottom})
        return True
    U.EnumWindows(each, 0)
    return sorted(out, key=lambda w: (not w["file"], -w["w"] * w["h"]))


def same(a, b):
    return bool(a and b) and os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def window_of(src):
    """그 파일을 열어 둔 창"""
    return next((w for w in every() if same(w["file"], src)), None)


# ── 비추기 ──
def grab(h):
    """창의 지금 모습 → (그림, 지문). 다른 창에 가려져 있어도 된다. 내려 둔 창은 찍을 수 없다"""
    sharp()
    r = wt.RECT()
    if not U.IsWindow(h) or not U.GetClientRect(h, ctypes.byref(r)) or r.right < 50:
        return None
    w, hh = r.right, r.bottom
    dc = U.GetDC(h)
    m, b = G.CreateCompatibleDC(dc), G.CreateCompatibleBitmap(dc, w, hh)
    old = G.SelectObject(m, b)
    try:
        if not U.PrintWindow(h, m, 3):                              # 창의 안쪽만, 그래픽 카드가 그린 것까지
            return None
        i, buf = Head(40, w, -hh, 1, 32, 0, 0, 0, 0, 0, 0), ctypes.create_string_buffer(w * hh * 4)
        G.GetDIBits(m, b, 0, hh, buf, ctypes.byref(i), 0)
    finally:
        G.SelectObject(m, old)
        G.DeleteObject(b)
        G.DeleteDC(m)
        U.ReleaseDC(h, dc)
    return Image.frombuffer("RGB", (w, hh), buf, "raw", "BGRX", 0, 1), zlib.crc32(buf)


def view(after, wide=1280, only=False):
    """지금 화면(jpg)과 그 번호. 달라질 때까지 2.5초쯤 기다린다. only = 카메라가 찍는 네모만"""
    if not SEE["hwnd"]:
        raise ValueError("비추는 Blender 창이 없습니다")
    if not U.IsWindow(SEE["hwnd"]):
        SEE.update(hwnd=0)
        raise ValueError("Blender 창이 닫혔습니다")
    end = time.time() + 2.5
    while True:
        with LOCK:
            if time.time() - SHOT["at"] > (0.045 if time.time() - SHOT["new"] < 3 else 0.3) and not U.IsIconic(SEE["hwnd"]):      # 멈춰 있는 동안에는 덜 자주 찍는다
                got = grab(SEE["hwnd"])
                SHOT["at"] = time.time()
                if got and got[1] != SHOT["crc"]:
                    SHOT.update(im=got[0], crc=got[1], n=SHOT["n"] + 1, jpg={}, new=time.time())
            if SHOT["im"] is not None and (SHOT["n"] > after or time.time() > end):
                k = (wide, only)
                if k not in SHOT["jpg"]:
                    im, box = SHOT["im"], told().get("frame_box") if only else None
                    if box:
                        x0, y0, x1, y1 = [max(0, v) for v in box]
                        if x1 - x0 > 60 and y1 - y0 > 40:
                            im = im.crop((x0, y0, min(im.width, x1), min(im.height, y1)))
                    if im.width > wide:
                        im = im.resize((wide, round(im.height * wide / im.width)), Image.BILINEAR)
                    b = io.BytesIO()
                    im.save(b, "JPEG", quality=84)
                    SHOT["jpg"][k] = b.getvalue()
                return SHOT["jpg"][k], SHOT["n"]
            if time.time() > end:
                raise ValueError("Blender 창을 내려 두어 비출 수 없습니다" if U.IsIconic(SEE["hwnd"]) else "Blender 창을 찍지 못했습니다")
        time.sleep(0.02)


def show(pid, sid, src=""):
    """그 파일을 열어 둔 창을 비춘다. src 가 없으면 지금 켜져 있는 창 아무것이나"""
    w = window_of(src) if src else next(iter(every()), None)
    if w is None:
        SEE.update(hwnd=0, pid=pid, sid=sid, src=src)
    else:
        if SEE["hwnd"] != w["hwnd"]:
            SHOT.update(im=None, crc=0, jpg={})
            TOLD.update(at=0.0, x={})
        SEE.update(hwnd=w["hwnd"], pid=pid, sid=sid, src=src)
    return state()


def hide():
    """비추기를 멈춘다. 창은 그대로 둔다"""
    SEE.update(hwnd=0, pid="", sid="", src="")
    SHOT.update(im=None, crc=0, jpg={})
    return {"on": False}


def state():
    """비추는 창의 지금 모습. 작업하다가 다른 파일을 열었으면 그것도 알린다"""
    if not SEE["hwnd"] or not U.IsWindow(SEE["hwnd"]):
        return {"on": False}
    w = next((w for w in every() if w["hwnd"] == SEE["hwnd"]), None)
    if w is None:
        return {"on": False}
    t = told()
    mine = t.get("pid") == w["pid"]
    return {"on": True, "real": True, "pid": SEE["pid"], "sid": SEE["sid"], "name": w["name"], "dirty": w["dirty"], "min": w["min"], "other": bool(SEE["src"]) and not same(w["file"], SEE["src"]), "mcp": mine, **({k: t[k] for k in ("playing", "frame", "start", "end") if k in t} if mine else {}), "box": bool(mine and t.get("frame_box"))}


def front(src=""):
    """그 창을 맨 앞으로. 뒤에서 도는 프로그램은 창을 앞으로 꺼낼 수 없게 막혀 있어, 한 번 내렸다가 올린다"""
    w = window_of(src) if src else next((w for w in every() if w["hwnd"] == SEE["hwnd"]), None)
    if w is None:
        return False
    if U.GetForegroundWindow() != w["hwnd"]:
        U.ShowWindow(w["hwnd"], 6)
        time.sleep(0.25)
        U.ShowWindow(w["hwnd"], 9)
    return True


def open_file(src):
    """그 파일을 실제 Blender 로 연다(파일을 두 번 누른 것과 같다. 그래서 사용자의 설정과 MCP 가 함께 켜지고, 웹앱을 꺼도 남는다). 이미 열려 있으면 앞으로"""
    if link.BOX:
        raise ValueError("Docker 안에서는 Blender 창을 열 수 없습니다. 꾸러미의 blend 폴더에 있는 %s 를 이 컴퓨터의 Blender 로 직접 여세요. 고쳐 저장하면 결과가 저절로 바뀝니다" % os.path.basename(src))
    if front(src):
        return "front"
    if not WIN:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", src])
        return "open"
    os.startfile(src)                                               # noqa: S606
    for _ in range(80):
        time.sleep(0.5)
        w = window_of(src)
        if w:
            for _ in range(16):                                     # MCP 가 켜져 있으면, 파일을 열 때 풀리는 '빛까지 보기'를 되살리고 재생한다. 저장되는 것은 아니다
                if ask_state().get("pid") == w["pid"]:
                    try:
                        ask(LOOK)
                    except (OSError, ValueError):
                        pass
                    break
                time.sleep(0.5)
            return "open"
    raise ValueError("Blender 가 열리지 않았습니다. 파일을 직접 두 번 눌러 열어 보세요")


# ── MCP for Blender ── 켜져 있으면 재생과 저장 안 한 것까지 다룬다
STATE = """
import bpy, json, os
from bpy_extras.view3d_utils import location_3d_to_region_2d
w = bpy.context.window_manager.windows[0]
sc, out = w.scene, {"pid": os.getpid(), "file": bpy.data.filepath, "playing": bool(w.screen.is_animation_playing)}
out.update(frame=sc.frame_current, start=sc.frame_start, end=sc.frame_end)
for a in w.screen.areas:
    if a.type == "VIEW_3D" and sc.camera and a.spaces.active.region_3d.view_perspective == "CAMERA":
        r = next(r for r in a.regions if r.type == "WINDOW")
        P = [location_3d_to_region_2d(r, a.spaces.active.region_3d, sc.camera.matrix_world @ v) for v in sc.camera.data.view_frame(scene=sc)]
        if all(P):
            X, Y = [p.x for p in P], [p.y for p in P]
            out["frame_box"] = [round(r.x + max(0, min(X))), round(w.height - r.y - min(r.height, max(Y))), round(r.x + min(r.width, max(X))), round(w.height - r.y - max(0, min(Y)))]
        break
print("@@" + json.dumps(out))
"""
LOOK = """
import bpy
w = bpy.context.window_manager.windows[0]
V = [a for a in w.screen.areas if a.type == "VIEW_3D"]
for a in V:
    s = a.spaces.active
    s.show_region_ui = s.show_region_toolbar = False
    if s.region_3d.view_perspective == "CAMERA":
        s.shading.type = "RENDERED"
if V and not w.screen.is_animation_playing:
    with bpy.context.temp_override(window=w, screen=w.screen, area=V[0]):
        bpy.ops.screen.animation_play()
"""
DO = {
    "play": "import bpy\nw = bpy.context.window_manager.windows[0]\nif bool(w.screen.is_animation_playing) != %s:\n    with bpy.context.temp_override(window=w, screen=w.screen):\n        bpy.ops.screen.animation_play()",
    "at": "import bpy\nw = bpy.context.window_manager.windows[0]\nif w.screen.is_animation_playing:\n    with bpy.context.temp_override(window=w, screen=w.screen):\n        bpy.ops.screen.animation_play()\nw.scene.frame_set(round(w.scene.frame_start + (w.scene.frame_end - w.scene.frame_start) * %f))",
    "save": "import bpy\nbpy.ops.wm.save_as_mainfile(filepath=%r, copy=True, relative_remap=True, compress=True)\nprint('@@{}')",
}


def ask(code, wait=5.0):
    """켜져 있는 Blender 에 짧은 일을 시킨다 → 찍어 낸 글. MCP 가 없으면 OSError"""
    with socket.create_connection(("127.0.0.1", MCP), timeout=0.6) as s:
        s.settimeout(wait)
        s.sendall(json.dumps({"type": "execute_code", "params": {"code": code}}).encode())
        b = b""
        while True:
            x = s.recv(65536)
            if not x:
                raise OSError("Blender 가 답하지 않았습니다")
            b += x
            try:
                r = json.loads(b)
                break
            except ValueError:
                continue
    if r.get("status") != "success":
        raise ValueError(str(r.get("message") or r)[:300])
    return str((r.get("result") or {}).get("result", ""))


def ask_state():
    try:
        m = re.search(r"^@@(.*)$", ask(STATE, 2.0), re.M)
        return json.loads(m[1]) if m else {}
    except (OSError, ValueError):
        return {}


def told():
    """MCP 가 알려 준 것. 1.2초에 한 번만 묻는다(Blender 가 바쁘면 앞의 답을 쓴다)"""
    if time.time() - TOLD["at"] > 1.2:
        TOLD["at"] = time.time() + (0 if TOLD["x"] else 3)           # MCP 가 없는 Blender 에는 덜 자주 묻는다
        TOLD["x"] = ask_state()
    return TOLD["x"]


def do(what, u=0.0):
    """재생 · 멈춤 · 그때로"""
    if not SEE["hwnd"]:
        raise ValueError("비추는 Blender 창이 없습니다")
    w = next((w for w in every() if w["hwnd"] == SEE["hwnd"]), {})
    if ask_state().get("pid") != w.get("pid"):
        raise ValueError("이 Blender 에는 MCP for Blender 가 켜져 있지 않아 웹앱에서 움직일 수 없습니다. Blender 창에서 직접 재생해 주세요")
    try:
        ask(DO["at"] % min(1.0, max(0.0, float(u))) if what == "at" else DO["play"] % (what == "play"))
    except OSError:
        raise ValueError("Blender 가 바빠 답하지 않았습니다. 잠시 뒤에 다시 해 주세요")
    TOLD["at"] = 0.0
    return state()


def save_copy(src, dst):
    """지금 열린 Blender 의 모습 그대로(저장 안 한 것까지) 사본을 받는다. 사용자의 파일은 건드리지 않는다"""
    t = ask_state()
    if not t:
        raise ValueError("Blender 에 MCP for Blender 가 켜져 있지 않습니다. Blender 에서 저장(Ctrl+S)하면 저절로 들어옵니다")
    if not same(t.get("file"), src):
        raise ValueError("지금 열린 Blender 에는 다른 파일이 떠 있습니다: %s" % (os.path.basename(t.get("file") or "") or "저장하지 않은 새 파일"))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        ask(DO["save"] % dst, 60.0)
    except OSError:
        raise ValueError("Blender 가 바빠 사본을 받지 못했습니다. 재생을 멈추고 다시 해 주세요")
    if not os.path.exists(dst):
        raise ValueError("사본을 받지 못했습니다. Blender 에서 저장(Ctrl+S)하면 저절로 들어옵니다")
    return dst


# ── 파일 찾기 ──
def recent(folders=(), skip=(), n=14):
    """최근에 연 Blender 파일과, 정한 폴더들에 있는 것. 새것부터 → [{path, name, where, ago}]. skip 폴더와 임시 폴더의 것은 뺀다"""
    F, home = {}, os.path.expanduser("~")
    skip = [os.path.normcase(os.path.realpath(d)) + os.sep for d in (tempfile.gettempdir(), *skip)]
    base = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
    for v in os.listdir(base) if os.path.isdir(base) else []:
        try:
            for x in open(os.path.join(base, v, "config", "recent-files.txt"), encoding="utf-8", errors="replace"):
                F[os.path.normcase(x.strip())] = x.strip()
        except OSError:
            pass
    for d in folders:
        for at, dirs, files in os.walk(d):
            if at[len(d):].count(os.sep) >= 3:
                dirs[:] = []
            dirs[:] = [x for x in dirs if not x.startswith((".", "node_modules", "__pycache__"))]
            F.update({os.path.normcase(p): p for p in (os.path.join(at, f) for f in files if f.lower().endswith(".blend"))})
    out = []
    for p in F.values():
        try:
            if not os.path.normcase(os.path.realpath(p)).startswith(tuple(skip)):
                out.append((os.path.getmtime(p), p))
        except OSError:
            continue
    return [{"path": p, "name": os.path.basename(p), "where": os.path.dirname(p).replace(home, "~"), "ago": round(time.time() - t)} for t, p in sorted(out, reverse=True)[:n]]


def pick(at=""):
    """이 컴퓨터에 파일 고르는 창을 띄운다 → 고른 파일의 자리(그만두면 빈 글)"""
    if link.BOX:
        raise ValueError("Docker 안에서는 파일 고르는 창을 띄울 수 없습니다. Blender 파일을 꾸러미의 blend 폴더에 넣으면 오른쪽 칸의 '최근 파일'에 나옵니다")
    code = ("import sys, tkinter as t, tkinter.filedialog as f\nr = t.Tk(); r.withdraw(); r.attributes('-topmost', True); r.update()\n"
            "p = f.askopenfilename(parent=r, title='BLOCKOUT 으로 쓸 Blender 파일', filetypes=[('Blender 파일', '*.blend')], initialdir=sys.argv[1] or None)\nsys.stdout.reconfigure(encoding='utf-8'); print(p)")
    r = subprocess.run([sys.executable, "-c", code, at], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, **({"creationflags": 0x08000000} if WIN else {}))
    p = (r.stdout.strip().splitlines() or [""])[-1]
    return os.path.normpath(p) if p else ""
