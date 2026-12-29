# -*- coding: utf-8 -*-
"""이 컴퓨터에 진짜 Blender 창을 하나 띄워 두고, 그 화면을 BLOCKOUT 노드로 보낸다(안에서 도는 것은 blender_live.py).
창은 다른 창 뒤에 열리고, 작품이나 화면을 바꾸면 같은 창이 따라 바뀐다. 다른 작업자는 화면만 보고, 창을 다루는 것은 이 컴퓨터의 주인만 한다."""
import io
import json
import os
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from PIL import Image

import engine as E

HERE = os.path.dirname(os.path.abspath(__file__))
W = {"proc": None, "port": 0, "key": "", "pid": "", "sid": "", "why": ""}
LOCK = threading.Lock()


def up():
    return W["proc"] is not None and W["proc"].poll() is None


def call(path, data=None, timeout=6):
    q = urllib.request.Request("http://127.0.0.1:%d%s%sk=%s" % (W["port"], path, "&" if "?" in path else "?", W["key"]), json.dumps(data).encode() if data is not None else None)
    with urllib.request.urlopen(q, timeout=timeout) as r:
        return r.read(), r.headers


def show(pid, sid):
    """그 화면을 창에 띄운다. 창이 없으면 연다(3~6초)"""
    d = E.folder(pid)
    if not os.path.exists(os.path.join(d, "out", "scene.blend")):
        raise ValueError("먼저 BLOCKOUT 을 만들어 주세요")
    with LOCK:
        if not up():
            exe = E.bridge(pid, "blender").get("exe")
            if not exe:
                raise ValueError("Blender 를 찾지 못했습니다. 설치한 뒤 다시 해 주세요")
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            W.update(port=s.getsockname()[1], key=secrets.token_hex(8), pid=pid)
            s.close()
            W["proc"] = subprocess.Popen([exe, "--factory-startup", "--no-window-focus", "--window-geometry", "80", "80", "1400", "820", "-P", os.path.join(HERE, "blender_live.py"), "--", d, str(W["port"]), W["key"]],
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if not up():
                    raise ValueError("Blender 창이 바로 닫혔습니다. Blender 를 직접 한 번 열어 보고 다시 해 주세요")
                try:
                    call("/state", timeout=1)
                    break
                except OSError:
                    time.sleep(0.2)
        W.update(pid=pid, sid=sid)
        call("/do", {"do": "show", "root": d, "sid": sid, "play": True})
    return state()


def state():
    if not up():
        return {"on": False, "pid": "", "sid": ""}
    try:
        s = json.loads(call("/state", timeout=2)[0])
    except (OSError, ValueError):
        s = {}
    return {"on": True, "pid": W["pid"], "sid": W["sid"], "answer": s.get("answer", {}), "error": s.get("error", "")}


def view(after):
    """지금 화면(jpg)과 그 번호. 새 그림이 나올 때까지 2.5초쯤 기다린다"""
    if not up():
        raise ValueError("Blender 창이 닫혀 있습니다")
    for _ in range(4):                                              # 창이 막 열렸으면 첫 그림까지 조금 더 기다린다
        b, h = call("/view?after=%d" % after)
        if b:
            break
    else:
        raise ValueError("Blender 가 준비하는 중입니다")
    out = io.BytesIO()
    Image.open(io.BytesIO(b)).convert("RGB").save(out, "JPEG", quality=82)
    return out.getvalue(), h.get("X-N", "0")


def do(k):
    """창에 시키기: 재생·멈춤·그때로·돌려 보기·확대·밖에서 본 자리로"""
    if not up():
        raise ValueError("Blender 창이 닫혀 있습니다")
    if k.get("do") == "here":                                       # 지금 돌려 본 각도 → 카메라 값
        n = "%d" % (time.time() * 1000)
        call("/do", {"do": "here", "id": n})
        for _ in range(30):
            a = json.loads(call("/state")[0]).get("answer") or {}
            if a.get("id") == n:
                return {x: a[x] for x in ("eye", "look", "lens")}
            time.sleep(0.1)
        raise ValueError("Blender 가 답하지 않았습니다. 다시 눌러 주세요")
    call("/do", {x: k[x] for x in ("do", "u", "dx", "dy", "d") if x in k})
    return {}


def close():
    """내가 연 창만 닫는다"""
    if up():
        try:
            call("/do", {"do": "quit"})
            W["proc"].wait(6)
        except (OSError, urllib.error.URLError, subprocess.TimeoutExpired):
            W["proc"].terminate()
    W.update(proc=None, pid="", sid="")
    return state()
