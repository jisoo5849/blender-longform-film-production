# -*- coding: utf-8 -*-
"""작품 폴더를 만들고, 노드 그래프를 agent.md 의 작업 폴더 꼴(scene/ 의 파일들)로 바꾼다.
그리고 만드는 일(Blender, ComfyUI, MiniMax H3)을 차례로 돌린다. 규칙과 승인은 모두 작품 폴더의 tools/film.py 가 지킨다."""
import hashlib
import json
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

import link
import local

HERE = os.path.dirname(os.path.abspath(__file__))
WORKS = os.environ.get("BLOCKOUT_WORKS") or os.path.join(HERE, "작품")
PY = sys.executable
HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}          # 명령을 부를 때 검은 창이 뜨지 않게
KINDS = ("motion", "face", "camera", "place")
KO = {"motion": "동작", "face": "표정", "camera": "카메라 구도", "place": "배경"}
RATIO = {"16:9": (1920, 1056, 1280, 704, 848, 464), "9:16": (1056, 1920, 704, 1280, 464, 848), "1:1": (1408, 1408, 944, 944, 624, 624)}      # 완성본 · 본편 영상 모델 · 초안
LOOKS = {
    "real": ("실사", "an unretouched still from real film footage shot on a cinema camera, natural muted colours, soft contrast, fine film grain, slightly imperfect focus. No HDR look, nothing may look like plastic",
             "Real film footage shot on location, natural light, documentary look"),
    "semi": ("반실사", "a finished frame of a high-end semi-realistic 3D animated feature film: real skin, real single hairs, real cloth, soft cinematic light with real soft shadows. No drawn outlines, no text",
             "High-end semi-realistic 3D animated feature film, soft cinematic light, natural living movement"),
    "anime": ("손그림", "a finished frame of a hand-drawn 2D animated film: clean ink outlines, flat cel colours with one shadow tone, painted background. No 3D shading, no photo texture", "Hand-drawn 2D animated film, clean outlines, flat colours"),
}
LOCK = threading.RLock()


def read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_text(p, text):
    """내용이 같으면 쓰지 않는다(고친 때가 바뀌면 다시 지어야 하는 줄 안다)"""
    try:
        with open(p, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(p + ".part", p)
    return True


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=1) + "\n"


def folder(pid):
    if not re.match(r"^[a-z][a-z0-9]{1,30}$", pid or ""):
        raise ValueError("작품 이름이 잘못됐습니다")
    return os.path.join(WORKS, pid)


# ── 작품 ──
def base():
    """지금 이어진 ComfyUI 의 주소(link.py 가 같은 네트워크과 VPN 가운데 고른다)"""
    return link.NOW["comfy"]


def works():
    out = []
    for d in sorted(os.listdir(WORKS)) if os.path.isdir(WORKS) else []:
        g = read_json(os.path.join(WORKS, d, "graph.json"))
        if g:
            film = os.path.join(WORKS, d, "out", "film.mp4")
            looks = os.path.join(WORKS, d, "out", "look")
            pic = next(("out/look/" + f for f in sorted(os.listdir(looks))), "") if os.path.isdir(looks) else ""
            pic = pic or next(("out/guide/" + f for f in ("%s_first_block.png" % s["id"] for s in plan_of(g)["shots"]) if os.path.exists(os.path.join(WORKS, d, "out", "guide", f))), "")
            out.append({"id": d, "title": g.get("title", d), "saved": os.path.getmtime(os.path.join(WORKS, d, "graph.json")), "film": os.path.exists(film), "pic": pic, "shots": len(plan_of(g)["shots"]), "sec": sum(s["sec"] for s in plan_of(g)["shots"])})
    return sorted(out, key=lambda x: -x["saved"])


def unpack(d, cards=True):
    """agent.md 에 담긴 프로그램을 작품 폴더에 꺼낸다(agent.md 의 0단계와 같다). 작품을 열 때마다 새 판인지 견주고, 모델 카드는 처음에만"""
    text = open(os.path.join(HERE, "agent.md"), encoding="utf-8").read()
    for name, code in re.findall(r"file: (\S+) -->\n~{4}\w*\n(.*?)~{4}\n", text, re.S):
        if name.startswith("tools/") or cards and name == "scene/models.json":
            write_text(os.path.join(d, name), code)


UNPACKED = {}


def current(pid):
    """작품 폴더의 도구를 이 앱의 판과 맞춘다. 켠 뒤 그 작품을 처음 다룰 때 한 번(예전에 만든 작품에는 옛 도구가 들어 있다)"""
    at = os.path.getmtime(os.path.join(HERE, "agent.md"))
    if UNPACKED.get(pid) != at and os.path.isdir(os.path.join(folder(pid), "scene")):
        unpack(folder(pid), cards=False)
        UNPACKED[pid] = at


def seat():
    """이 컴퓨터의 두 글자. GPU 서버의 입력 폴더는 모두가 함께 써서, 두 컴퓨터가 같은 날 만든 작품의 번호가 같으면 서로의 사진을 덮어쓴다"""
    k = int(hashlib.md5(("%s %s" % (platform.node(), os.path.expanduser("~"))).encode()).hexdigest(), 16) % 676
    return chr(97 + k // 26) + chr(97 + k % 26)


def create(title, secs=(4, 4, 4), total=None):
    """새 작품. total = 사용자가 정한 총 재생 시간(초). 정하지 않았으면 화면 길이의 합이 곧 총 시간이다"""
    n = time.strftime("f%m%d") + seat()
    pid = next(p for p in (n + (chr(97 + i) if i < 26 else "z%d" % i) for i in range(999)) if not os.path.exists(os.path.join(WORKS, p)))
    os.makedirs(os.path.join(folder(pid), "scene"))
    unpack(folder(pid))
    g = blank(title or "새 작품", secs)
    if total:
        plan_of(g)["total"] = total
    save(pid, g)
    return pid


def travels(c, people):
    """걷는 사람을 따라 카메라가 함께 이동하는가"""
    return bool(c.get("follow")) and max([float(p.get("go") or 2) for p in people if p.get("do") == "walk"] or [0]) > 1.5


def moments(sec, far=False):
    """사진을 묶을 순간. 긴 화면은 4.5초마다 하나씩 더 묶는다(얼굴과 배경이 흘러가지 않게). 시각은 0.25초 단위라 초당 24장과 16장짜리 영상에서 같은 순간이 된다.
    걷는 사람을 따라가는 카메라(far)는 첫 사진만 묶는다. 같은 거리가 이어질 뿐인데 뒤 사진은 따로 그려져 창문과 간판의 자리가 다르고, 영상이 거기에 맞추느라 건물이 녹듯이 바뀐다"""
    if far:
        return {"first": 0}
    k = max(1, math.ceil(sec / 4.5))
    return {"first": 0, **{"m%d" % i: round(i * sec / k * 4) / 4 / sec for i in range(1, k)}, "last": 1}


def new_shot(i, sec):
    return {"id": "s%02d" % (i + 1), "sec": sec, "see": "", "know": "", "feel": "", "why": "", "act": "", "sound": "", "place": "", "light": "", "who": [], "pose": "", "camera": {}}


def grow(g, what, x, y, /, **data):
    """노드 하나 더하기"""
    k = max([int(n["id"][1:]) for n in g["nodes"] if n["id"][1:].isdigit()] or [0]) + 1
    g["nodes"].append({"id": "n%d" % k, "type": what, "x": x, "y": y, "data": data})
    return g["nodes"][-1]


def tie(g, a, out, b, into):
    """선 잇기"""
    ln = {"from": a["id"], "out": out, "to": b["id"], "in": into}
    if ln not in g["links"]:
        g["links"].append(ln)


def fit_rows(g):
    """샷 표의 화면마다 레퍼런스·기준 이미지·BLOCKOUT·실사 노드가 한 벌씩 있게 맞춘다. 모자라면 더하고, 없어진 화면의 것은 뺀다(화면의 syncShots 와 같다)"""
    plan = by_type(g, "plan")[0]
    ids = [s["id"] for s in plan["data"]["shots"]]
    gone = {n["id"] for n in g["nodes"] if n["type"] in ("look", "block", "real") and n["data"].get("sid") not in ids}
    for n in by_type(g, "ref"):
        to = {ln["to"] for ln in g["links"] if ln["from"] == n["id"]}
        if to and to <= gone:
            gone.add(n["id"])
    g["nodes"] = [n for n in g["nodes"] if n["id"] not in gone]
    g["links"] = [ln for ln in g["links"] if ln["from"] not in gone and ln["to"] not in gone and not (ln["from"] == plan["id"] and ln["out"] not in ids)]
    review = (by_type(g, "review") or [grow(g, "review", 2480, 60)])[0]
    for i, sid in enumerate(ids):
        y, new = 60 + i * 560, node_for(g, "look", sid) is None
        look, block, real = [node_for(g, k, sid) or grow(g, k, x, y, sid=sid) for k, x in (("look", 1240), ("block", 1620), ("real", 2040))]
        for a, out, b, into in ((plan, sid, look, "shot"), (look, "look", block, "look"), (block, "block", real, "block"), (real, "clip", review, "clips")):
            tie(g, a, out, b, into)
        if new:
            for k in ("motion", "face", "camera"):
                tie(g, grow(g, "ref", 880, y, kind=k, items=[], text=""), "ref", look, k)
            place = next((n for n in by_type(g, "ref") if n["data"]["kind"] == "place"), None) or grow(g, "ref", 880, y, kind="place", items=[], text="")
            tie(g, place, "ref", look, "place")
    return g


def blank(title, secs):
    """새 작품의 처음 그래프: 맨 앞에 화면 수와 초, 화면마다 한 줄, 배경 노드는 모든 화면이 함께 쓴다"""
    g = {"title": title, "nodes": [], "links": [], "view": {"x": 0, "y": 0, "k": 0.7}, "engine": "comfy", "quality": "final"}
    cut, story, cast = grow(g, "cut", 40, 60), grow(g, "scenario", 40, 420, text=""), grow(g, "people", 40, 640, list=[])
    plan = grow(g, "plan", 420, 60, ratio="16:9", look="real", shots=[new_shot(i, s) for i, s in enumerate(secs)])
    for a, k in ((cut, "cut"), (story, "story"), (cast, "cast")):
        tie(g, a, k, plan, k)
    return fit_rows(g)


def load(pid):
    """작품의 그래프. 예전 판에서 만든 것이면 새 노드(화면 수와 초)를 더해서 준다"""
    g = read_json(os.path.join(folder(pid), "graph.json"))
    if g and not by_type(g, "cut") and by_type(g, "plan"):
        tie(g, grow(g, "cut", 40, 60), "cut", by_type(g, "plan")[0], "cut")
        g.pop("laid", None)                                         # 한 번 줄을 다시 맞춘다
    return g


FREE = {"bed", "text", "say", "said", "ko", "see", "know", "feel", "why", "act", "sound", "place", "light", "pose", "name", "word", "look", "note", "link", "title", "search", "style", "film", "first", "last", "mid"}      # 사람이 쓰는 글. 화면이 보여 줄 때 꺾쇠를 풀어 쓴다
ODD = re.compile(r'["<>`\\\x00-\x1f]')


def safe(x, key=""):
    """화면에서 온 값. 번호·종류·파일 이름처럼 화면에 그대로 끼워 넣는 칸에는 꺾쇠와 따옴표를 받지 않는다(함께 쓰는 사람의 화면에서 엉뚱한 것이 돌지 않게)"""
    if isinstance(x, dict):
        return {k: safe(v, k) for k, v in x.items() if isinstance(k, str) and len(k) < 60 and not ODD.search(k)}
    if isinstance(x, list):
        return [safe(v, key) for v in x[:4000]]
    if isinstance(x, str):
        return x[:20000] if key in FREE else "" if ODD.search(x) else x[:500]
    return x if isinstance(x, (int, float, bool)) or x is None else None


def total_of(x):
    """총 재생 시간으로 받아도 되는 값인가 → 초(정수) 또는 None"""
    return round(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and 1 <= x <= 1440000 else None


def sound_node(n):
    """받아도 되는 노드인가. 돌려줌: 다듬은 노드 또는 None"""
    if not isinstance(n, dict) or not re.match(r"^n\w{1,24}$", str(n.get("id"))) or n.get("type") not in NODES or not isinstance(n.get("data"), dict) or not all(isinstance(n.get(k), (int, float)) for k in "xy"):
        return None
    t, d = n["type"], safe(n["data"])
    if t in ("look", "block", "real") and not re.match(r"^s\d{2,4}$", str(d.get("sid"))) or t == "ref" and (d.get("kind") not in KINDS or not isinstance(d.get("items"), list)):
        return None
    if t == "ref":
        d["items"] = [i for i in d["items"] if isinstance(i, dict) and (not i.get("link") or re.match(r"^https?://", str(i["link"]))) and ".." not in str(i.get("file", ""))]
    if t == "people":
        d["list"] = [p for p in d.get("list") or [] if isinstance(p, dict) and re.match(r"^[a-z][a-z0-9]{0,7}$", str(p.get("id"))) and ".." not in "%s%s" % (p.get("front", ""), p.get("pic", ""))]
    if t == "plan":
        S = [s for s in d.get("shots") or [] if isinstance(s, dict) and re.match(r"^s\d{2,4}$", str(s.get("id"))) and isinstance(s.get("sec"), (int, float)) and isinstance(s.get("who"), list)]
        if not S or len(S) != len(d["shots"]) or d.get("ratio") not in RATIO or d.get("look") not in LOOKS:
            return None
        if "total" in d and total_of(d["total"]) is None:            # 총 재생 시간(초)
            d.pop("total")
    if t == "block" and "real" in d:                                # 어느 파일인지는 이 컴퓨터의 장부(links.json)에만 있다. 화면에서는 번호만 받는다
        k = str((d["real"] or {}).get("id") if isinstance(d["real"], dict) else "")
        d.pop("real")
        if re.match(r"^r\d{1,4}$", k):
            d["real"] = {"id": k}
    if t == "block" and isinstance(d.get("stage"), dict):
        d["stage"] = {"people": [p for p in d["stage"].get("people") or [] if isinstance(p, dict) and re.match(r"^[a-z][a-z0-9]{0,7}$", str(p.get("who")))], "things": [t for t in d["stage"].get("things") or [] if isinstance(t, dict) and t.get("kind") in ("box", "wall", "chair", "table", "car", "tree", "lamp", "stairs", "cyl", "ball")]}
    return {"id": n["id"], "type": t, "x": n["x"], "y": n["y"], "data": d}


def patch(pid, p):
    """화면에서 고친 노드만 받아 합친다. 여럿이 함께 고쳐도 서로의 것을 지우지 않는다. p = {rev, nodes: [바뀐 노드], gone: [지운 노드], tie: [이은 선], cut: [끊은 선], top: {제목·엔진…}}
    돌려줌: rev, 그리고 그사이 다른 사람이 고친 것이 있으면 합친 그래프"""
    with LOCK:
        g = load(pid)
        old = g.get("rev", 0)
        N = {n["id"]: n for n in g["nodes"]}
        for n in filter(None, map(sound_node, p.get("nodes") or [])):
            N[n["id"]] = n
        for i in p.get("gone") or []:
            N.pop(i, None)
        L, drop = g["links"], p.get("cut") or []
        L = [ln for ln in L if ln not in drop] + [ln for ln in p.get("tie") or [] if isinstance(ln, dict) and ln not in L and set(ln) == {"from", "out", "to", "in"} and all(re.match(r"^\w{1,30}$", str(v)) for v in ln.values())]
        g.update({k: v for k, v in safe(p.get("top") or {}).items() if k in ("title", "engine", "quality", "skip", "view", "laid", "hand")})
        g["nodes"], g["links"] = list(N.values()), [ln for ln in L if ln["from"] in N and ln["to"] in N]
        changed = save(pid, g)
        return {"rev": g["rev"], "changed": changed, **({"graph": g} if old != p.get("rev") else {})}


NODES = ("cut", "scenario", "people", "plan", "ref", "look", "block", "real", "review")


# ── 그래프 읽기 ──
def by_type(g, t):
    return [n for n in g["nodes"] if n["type"] == t]


def plan_of(g):
    n = next(iter(by_type(g, "plan")), None)
    return n["data"] if n else {"shots": [], "ratio": "16:9", "look": "real"}


def people_of(g):
    return [p for n in by_type(g, "people") for p in n["data"].get("list", []) if p.get("id")]


def node_for(g, kind, sid):
    return next((n for n in by_type(g, kind) if n["data"].get("sid") == sid), None)


def refs_for(g, sid):
    """그 화면의 기준 이미지 노드에 선으로 이은 레퍼런스: {칸: [노드, …]}"""
    look, out = node_for(g, "look", sid), {k: [] for k in KINDS}
    have = {n["id"]: n for n in g["nodes"]}
    for ln in g["links"]:
        n = have.get(ln["from"])
        if look and ln["to"] == look["id"] and n and n["type"] == "ref" and ln["in"] in out:
            out[ln["in"]].append(n)
    return out


def order_of(g):
    """최종 검수에 이은 차례(선을 이은 차례가 아니라 화면 번호 차례)"""
    return [s["id"] for s in plan_of(g)["shots"]]


# ── 그래프 → 작업 폴더 ──
MOVES = ("push", "slide", "rise", "orbit", "shake", "roll", "lens2", "follow", "aim", "hold", "when", "ease", "path", "look_path", "fly", "eye2", "look2", "from", "far", "shift", "shift2")      # stage.py 가 아는 카메라 기법(작업안내서의 연출-5)


def camera_of(g, sid, who):
    """BLOCKOUT 노드에서 정한 카메라. 안 정했으면 첫 사람의 허리 위, 사람이 없으면 넓게"""
    b = node_for(g, "block", sid)
    c = dict((b or {}).get("data", {}).get("camera") or {})
    keep = {}
    if c.get("mode") == "free" and c.get("eye") and c.get("look"):
        keep.update(eye=c["eye"], look=c["look"], lens=c.get("lens") or 35)
    elif who:
        on = c.get("on") if c.get("on") in who or c.get("on") == "all" and len(who) > 1 else who[0]
        keep.update(on=who if on == "all" else on, size=c.get("size") or "medium", side=c.get("side", -30), by="body")      # 무대 그림과 똑같이, 고개가 아니라 몸이 보는 쪽을 정면으로
        for k in ("up", "lens"):
            if c.get(k):
                keep[k] = c[k]
    else:
        keep.update(eye=[0, -7, 1.6], look=[0, 0, 1.2], lens=c.get("lens") or 28)
    main = (who or [None])[0] if c.get("on") in (None, "all") or c.get("on") not in who else c["on"]
    for k in MOVES:
        if c.get(k):
            keep[k] = main if c[k] is True and k in ("follow", "aim") else c[k]
    keep = {k: v for k, v in keep.items() if k not in ("follow", "aim") or v}      # 사람이 없는 화면에서 사람을 따라갈 수는 없다
    if "path" in keep and "eye" not in keep:                        # 길을 따라가는 카메라는 사람 기준으로 잡지 않는다
        keep = {k: v for k, v in keep.items() if k not in ("on", "size", "side", "up", "by")}
    return keep


def stage_of(g, sid, who):
    """BLOCKOUT 노드의 무대: 사람 자리와 동작, 물건. 안 정한 사람은 나란히 세운다"""
    b = node_for(g, "block", sid)
    st = (b or {}).get("data", {}).get("stage") or {}
    P = {p["who"]: p for p in st.get("people", []) if p.get("who") in who}
    out = []
    for i, w in enumerate(who):
        p = dict({"who": w, "x": round((i - (len(who) - 1) / 2) * 1.2, 2), "y": 0, "yaw": 0, "do": "auto"}, **P.get(w, {}))
        out.append(p)
    return {"people": out, "things": [t for t in st.get("things", []) if t.get("kind")]}


def motion_files(g, sid):
    """동작 레퍼런스에 담긴 동작 파일(fbx·bvh). 첫 파일은 첫 사람, 둘째 파일은 둘째 사람이 따라 한다"""
    return [i["file"] for n in refs_for(g, sid)["motion"] for i in n["data"].get("items", []) if str(i.get("file", "")).lower().endswith((".fbx", ".bvh"))]


def even(x):
    """1.0 과 1 을 같은 값으로. 파이썬이 쓴 연출안을 브라우저가 다시 저장하면 적는 법만 달라진다"""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return {k: even(v) for k, v in x.items()} if isinstance(x, dict) else [even(v) for v in x] if isinstance(x, (list, tuple)) else x


def poses(text, who, more, frames):
    """자세와 표정의 글 하나를 순간마다, 사람마다 나눈다. "a: 이를 악문 채; b: 고개를 숙임 -> 노려봄" 처럼 사람마다 적고, 끝에 달라지면 화살표 뒤에 적는다.
    누구인지 안 적으면 첫 사람의 것이다. more = 동작·표정 레퍼런스에 글로 적은 것(첫 사람)"""
    if not who:
        return {}
    q = re.split(r"(?:^|[;\n])\s*(%s)\s*:\s*" % "|".join(sorted(map(re.escape, who), key=len, reverse=True)), str(text or "").strip())
    said = {who[0]: q[0]}
    for w, x in zip(q[1::2], q[2::2]):
        said[w] = "; ".join(filter(None, (said.get(w, "").strip(), x.strip())))
    out = {}
    for i, k in enumerate(frames):
        row = {}
        for w in who:
            steps = [x.strip(" .;,") for x in re.split(r"\s*(?:->|→)\s*", said.get(w, "")) if x.strip(" .;,")]
            x = ", ".join(([steps[round(i * (len(steps) - 1) / max(1, len(frames) - 1))]] if steps else []) + (more if w == who[0] else []))
            if x:
                row[w] = x
        if row:
            out[k] = row
    return out


def compile_graph(pid, g):
    """scene/ 의 파일들을 쓴다. 바뀐 것만 고친다"""
    d, plan, cast = folder(pid), plan_of(g), people_of(g)
    ids, (W, H, w, h, dw, dh) = [p["id"] for p in cast], RATIO.get(plan.get("ratio"), RATIO["16:9"])
    text = "\n\n".join(n["data"].get("text", "").strip() for n in by_type(g, "scenario") if n["data"].get("text", "").strip())
    if text:
        write_text(os.path.join(d, "scene", "scenario.md"), text + "\n")
    _, style, film = LOOKS.get(plan.get("look"), LOOKS["real"])
    T = {"name": pid, "width": W, "height": H, "fps": 24, "model": "realmove", "style": plan.get("style") or style, "film": plan.get("film") or film,
         "cast": {p["id"]: {"word": p.get("word") or ("woman" if p.get("sex") == "f" else "man"), "he": "she" if p.get("sex") == "f" else "he", "height": float(p.get("height") or 1.7),
                            "body": p.get("body") if p.get("body") in ("adult", "child", "pillar") else "adult", "sex": "f" if p.get("sex") == "f" else "m", "look": p.get("look") or p.get("word") or "a person"} for p in cast}, "shots": []}
    R, D = {}, {}
    for s in plan["shots"]:
        sid, who, F = s["id"], [x for x in s.get("who", []) if x in ids], refs_for(g, s["id"])
        bare = lambda x: str(x or "").strip().rstrip(".")  # noqa: E731
        words = lambda k: ", ".join(bare(n["data"].get("text") or n["data"].get("say")) for n in F[k] if bare(n["data"].get("text") or n["data"].get("say")))  # noqa: E731, B023
        light = next((n["data"]["light"] for n in F["place"] if n["data"].get("light", "").strip()), "") or s.get("light", "")
        sec, own = max(1, int(s.get("sec") or 4)), real_of(pid, g, sid)
        at = moments(sec, not own and travels(camera_of(g, sid, who), stage_of(g, sid, who)["people"]))
        T["shots"].append({"id": sid, "sec": sec, "frames": at, "cast": who, "see": s.get("see", ""), "know": s.get("know", ""), "feel": s.get("feel", ""), "why": s.get("why", ""),
                           "camera": camera_of(g, sid, who), "place": words("place") or bare(s.get("place")) or "a plain place", "light": bare(light) or "natural light",
                           "pose": poses(s.get("pose"), who, [x for x in (words("motion"), words("face")) if x], at if len(at) > 1 else ("first", "last")), "act": bare(s.get("act")), "sound": s.get("sound", "")})
        row = {}
        for k in KINDS:
            E = []
            for n in F[k]:
                x = n["data"]
                E += [{"file": i["pic"]} for i in x.get("items", []) if i.get("kind") == "move" and i.get("pic")]      # 동작 파일은 그림이 아니라서, 대역으로 그려 본 자세를 함께 넘긴다
                E += [{q: i[q] for q in ("file", "link", "note", "at") if i.get(q)} for i in x.get("items", []) if i.get("file") or i.get("link")]
                said = (x.get("text") or x.get("say") or "").strip()
                if not x.get("items") and (x.get("ai") or said):
                    E.append({"ai": True, **({"note": said} if said else {})})
            if not E and k in (g.get("skip") or {}).get(sid, []):
                E = [{"none": True}]
            if E:
                row[k] = E
        if row:
            R[sid] = row
        if own:                                                     # 실제 Blender 파일로 정한 화면: 웹앱이 짓지 않는다
            T["shots"][-1].update(camera={}, blend=cell(own, who))
            continue
        D[sid] = stage_of(g, sid, who)
        code = os.path.join(d, "scene", "claude_%s.py" % sid)
        if os.path.exists(code):                                    # Claude 가 이 컴퓨터에서 따로 지은 부분(studio.py code). 웹에서는 넣을 수 없다
            D[sid]["code"], D[sid]["made"] = "scene/claude_%s.py" % sid, hashlib.md5(open(code, "rb").read()).hexdigest()[:8]
        files = motion_files(g, sid)
        for i, p in enumerate(D[sid]["people"]):
            f = files[i] if i < len(files) else ""
            if p.get("do") in (None, "", "auto"):
                p["do"], p["file"] = "mocap" if f else "stand", f
            if p["do"] == "mocap":
                p["file"] = p.get("file") or f
                if not p["file"] or not os.path.exists(os.path.join(d, p["file"])):
                    p["do"] = "stand"
    if T["shots"]:
        write_text(os.path.join(d, "scene", "shots.json"), dump(T))
    made = lambda s: [W, H, s["sec"], s["blend"], real_of(pid, g, s["id"])["stamp"]] if "blend" in s else [W, H, s["sec"], {k: v for k, v in s["camera"].items() if k != "by"}, D[s["id"]], [[T["cast"][w][k] for k in ("height", "body", "sex")] for w in s["cast"]], [SHAPE[t["kind"]] for t in D[s["id"]]["things"] if t["kind"] in SHAPE]]  # noqa: E731
    write_text(os.path.join(d, "scene", "marks.json"), dump({s["id"]: hashlib.md5(json.dumps(even(made(s)), sort_keys=True).encode()).hexdigest()[:12] for s in T["shots"]}))
    write_text(os.path.join(d, "scene", "refs.json"), dump(R))
    write_text(os.path.join(d, "scene", "scene.py"), SCENE.replace("@@DATA@@", json.dumps(D, ensure_ascii=False, sort_keys=True).replace("\\", "\\\\").replace("'''", "")))
    cards = read_json(os.path.join(d, "scene", "models.json"), {})
    way = {"how": "comfy", "do": "vace", "still": "trace", "takes": ["depth", "first", "mid", "last"], "sound": False, "fps": 16, "frames": "4n+1", "sec": [1, 3600], "camera": "free"}
    cards.update(realmove=dict(way, size=[w, h]), draft=dict(way, size=[dw, dh], **{"with": {"dense": 3}}), **local.cards(w, h, dw, dh))
    write_text(os.path.join(d, "scene", "models.json"), dump(cards))
    for name, flow in local.flows().items():
        write_text(os.path.join(d, "scene", name + ".json"), dump(flow))


SHAPE = {"car": 2}                                                  # 무대 물건의 모양을 바꿨으면 번호를 올린다. 그 물건이 있는 화면만 다시 지으면 된다
SCENE = r'''# -*- coding: utf-8 -*-
# 웹앱(BLOCKOUT 스튜디오)이 만든 파일입니다. 웹앱에서 고치면 다시 씁니다.
import importlib.util
import json
import math
import os

import stage as st

D = json.loads('''+"'''@@DATA@@'''"+r''')
ZERO = {k: (0, 0, 0) for k in ("pelvis", "spine", "neck", "head", "wrist_L", "wrist_R", "hip_L", "hip_R", "knee_L", "knee_R", "ankle_L", "ankle_R")}


def thing(sid, t):
    """물건 하나. 크기는 가로 w · 깊이 d · 높이 h (m), 자리는 바닥 가운데"""
    n, k, x, y, z = "%s_%s" % (sid, t["id"]), t["kind"], float(t.get("x", 0)), float(t.get("y", 0)), float(t.get("z", 0))
    w, d, h, a = float(t.get("w", 1)), float(t.get("d", 1)), float(t.get("h", 1)), math.radians(float(t.get("yaw", 0)))
    P = []
    if k == "cyl":
        P = [st.cyl(n + ".a", (0, 0, h / 2), w / 2, h)]
    elif k == "ball":
        P = [st.ball(n + ".a", (0, 0, h / 2), (w / 2, d / 2, h / 2))]
    elif k == "chair":
        P = [st.box(n + ".seat", (0, 0, h * 0.25), (w, d, h * 0.5)), st.box(n + ".back", (0, d / 2 - 0.03, h * 0.75), (w, 0.06, h * 0.5))]
    elif k == "table":
        P = [st.box(n + ".top", (0, 0, h - 0.03), (w, d, 0.06))] + [st.box(n + ".leg%d" % i, (sx * (w / 2 - 0.05), sy * (d / 2 - 0.05), h / 2 - 0.03), (0.06, 0.06, h - 0.06)) for i, (sx, sy) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1)))]
    elif k == "car":
        P = [st.box(n + ".body", (0, 0, h * 0.36), (w, d, h * 0.4)), st.box(n + ".cabin", (0, d * 0.04, h * 0.77), (w * 0.9, d * 0.56, h * 0.46))]
        for v in P[1].data.vertices:                                  # 지붕으로 갈수록 좁게. 반듯한 상자로만 지으면 실사에서 짐칸이나 상자로 그려지는 일이 있다
            if v.co.z > 0:
                v.co.x, v.co.y = v.co.x * 0.8, v.co.y * 0.6 + d * 0.02
        P += [st.cyl(n + ".wheel%d" % i, (sx * w * 0.46, sy * d * 0.3, h * 0.2), h * 0.2, 0.2, tilt=(0, 90)) for i, (sx, sy) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1)))]
    elif k == "tree":
        P = [st.cyl(n + ".trunk", (0, 0, h * 0.3), w * 0.07, h * 0.6), st.ball(n + ".leaf", (0, 0, h * 0.72), (w / 2, d / 2, h * 0.3))]
    elif k == "lamp":
        P = [st.cyl(n + ".pole", (0, 0, h / 2), 0.06, h), st.box(n + ".head", (0, -0.35, h), (0.22, 0.8, 0.12))]
    elif k == "stairs":
        c = max(2, round(h / 0.18))
        P = [st.box(n + ".s%d" % i, (0, (i + 0.5) * d / c - d / 2, (i + 1) * h / c / 2), (w, d / c, (i + 1) * h / c)) for i in range(c)]
    else:                                                          # box · wall · 그 밖
        P = [st.box(n + ".a", (0, 0, h / 2), (w, d, h), back=k == "wall")]
    e = st.group(n, *P)
    e.location, e.rotation_euler = (x, y, z), (0, 0, a)
    if k == "car":
        e["front"] = "car"                                            # 상자에는 앞뒤가 없어, 어느 쪽을 보는지 재어 그림 모델에게 말해 준다
    st.only_in(e, sid)


def deg(e):
    return [math.degrees(x) for x in e]


def seat_of(p, w, f0):
    """쳐다볼 곳이 있으면 고개를 그쪽으로 돌린 값(도), 없으면 정면"""
    J = st.CAST[w]["j"]
    if p.get("lookat") and p["lookat"] in st.CAST and p["lookat"] != w:
        st.look(w, p["lookat"], None, f0 if f0 > 1 else None)
        return deg(J["neck"].rotation_euler), deg(J["head"].rotation_euler)
    return [0, 0, 0], [0, 0, 0]


def breath(t, n, much=1.0):
    """숨과 무게 옮기기. 사람마다 박자가 달라 함께 흔들리지 않는다"""
    a, b, c = math.sin(1.55 * t + n * 1.9) * much, math.sin(0.62 * t + n * 2.7) * much, math.sin(0.41 * t + n * 4.1 + 1) * much
    return {"spine": (1.1 * a + 0.8 * b, 1.3 * b, 1.4 * c), "neck": (-0.5 * a, 0, 1.2 * c), "head": (-0.7 * a + 1.0 * c, 0.9 * b, 2.6 * c), "shoulder_L": (1.3 * b, -0.5 * a, 0), "shoulder_R": (-1.3 * c, 0.5 * a, 0), "elbow_L": (-2.2 * abs(b), 0, 0), "elbow_R": (-2.2 * abs(c), 0, 0)}


def plus(*P):
    """관절 값 더하기"""
    J = {}
    for q in P:
        for k, v in q.items():
            J[k] = tuple(x + y for x, y in zip(J.get(k, (0, 0, 0)), v))
    return J


def alive(w, sid, p, n, f0):
    """가만히 있거나 말하는 사람. 고개를 돌려 보기(turn)도 여기에서: 다른 데를 보다가 정한 때에 천천히 고개를 돌린다"""
    do = p.get("do")
    neck, head = seat_of(p, w, f0)
    base, away = dict(st.POSES["talk" if do == "talk" else "stand"]), float(p.get("away") or -55)

    def fn(u, t):
        k = 1.0
        if do == "turn":
            k = st.ease(t, float(p.get("start") or 0.4), float(p.get("start") or 0.4) + float(p.get("take") or 0.9))
        J = plus(base, breath(t, n), {"neck": [x * k for x in neck], "head": [x * k for x in head]})
        if do == "turn":
            J = plus(J, {"spine": (3 * (1 - k), 0, away * 0.18 * (1 - k)), "neck": (6 * (1 - k), 0, away * 0.35 * (1 - k)), "head": (9 * (1 - k), 0, away * 0.65 * (1 - k))})
        if do == "talk":
            J = plus(J, {"shoulder_R": (7 * math.sin(2.3 * t + n), 0, 0), "elbow_R": (12 * math.sin(2.9 * t + n * 2), 0, 0), "head": (2.5 * math.sin(2.1 * t + n), 0, 0)})
        return J
    st.dance(w, sid, fn)


def pin(w, *F):
    """그 화면의 처음과 끝에 지금 자세를 고정한다. 안 하면 다리처럼 이 화면에서 움직이지 않는 관절에 앞뒤 화면의 자세가 넘어온다"""
    for o in {id(x): x for x in [st.CAST[w]["root"], *st.CAST[w]["j"].values()]}.values():
        for f in F:
            o.keyframe_insert("rotation_euler", frame=f)
            if o.get("joint") in ("root", "pelvis"):
                o.keyframe_insert("location", frame=f)
        o["last"] = max(F)


def closest(sid, w, others):
    """다른 사람의 손이 이 사람의 얼굴이나 가슴에 가장 가까워지는 순간 → (프레임, 거리 m, 손, 그 사람)"""
    sc, s, best, h = st._scene(), st.shot(sid), None, st.CAST[w]["d"]["h"]
    for f in range(s["f0"], s["f1"] + 1):
        dg = st._show(sc, f)
        at = lambda k, z: st.CAST[w]["j"][k].evaluated_get(dg).matrix_world @ st.Vector((0, 0, z))  # noqa: E731, B023
        spots = (at("head", h * 0.5), at("spine", h * 1.6))
        for o in others:
            for q in "LR":
                hand = st.CAST[o]["j"]["wrist_" + q].evaluated_get(dg).matrix_world @ st.Vector((0, 0, -0.09))
                d = min((hand - x).length for x in spots)
                if best is None or d < best[1] - 0.02:
                    best = (f, d, q, o)
    return best


def film(p, sid):
    """받아 온 동작을 넣는다"""
    st.mocap(p["who"], p["file"], sid, at=(float(p["x"]), float(p["y"])), yaw=float(p["yaw"]), start=float(p.get("start") or 0), skip=float(p.get("skip") or 0), speed=float(p.get("speed") or 1), mirror=bool(p.get("mirror")), stay=bool(p.get("stay")), loop=bool(p.get("loop")))


def land(w, sid, hit, S):
    """때리는 손이 얼굴에 정확히 닿게: 때리는 사람이 선 자리를 거리에 맞게 옮기고, 닿는 순간 앞뒤로 팔을 그쪽으로 뻗는다. 돌려줌: 고친 뒤의 (프레임, 거리, 손, 그 사람)"""
    sc, f, q, o = st._scene(), hit[0], hit[2], hit[3]
    p, h = next((x for x in S if x["who"] == o), None), st.CAST[w]["d"]["h"]
    if p is None or p.get("do") != "mocap" or p.get("aim") is False or hit[1] > 0.9:
        return hit
    J, d = st.CAST[o]["j"], st.CAST[o]["d"]
    V = lambda: (st.CAST[w]["j"]["head"].evaluated_get(st._show(sc, f)).matrix_world @ st.Vector((0, 0, h * 0.42)), J["wrist_" + q].evaluated_get(st._show(sc, f)).matrix_world @ st.Vector((0, 0, -d["hand"] * 0.8)))  # noqa: E731
    face, hand = V()
    way = st.Vector((face.x - st.CAST[o]["root"].evaluated_get(st._show(sc, f)).matrix_world.translation.x, face.y - st.CAST[o]["root"].evaluated_get(st._show(sc, f)).matrix_world.translation.y, 0)).normalized()
    spot = face - way * (h * 0.5 + 0.02)                               # 얼굴의 앞면
    go = max(-0.6, min(0.6, (spot - hand).dot(way) - 0.03))           # 팔을 살짝 덜 편 만큼 가깝게
    p["x"], p["y"] = float(p["x"]) + way.x * go, float(p["y"]) + way.y * go
    film(p, sid)
    a, b, was = d["ua"], d["fa"] + d["hand"] * 0.8, {}
    s, A, B = st.shot(sid), round(0.26 * st.T["fps"]), round(0.2 * st.T["fps"])
    todo = []
    for g in range(max(s["f0"], f - A), min(s["f1"], f + B) + 1):
        k = st.ease((g - (f - A)) / A) if g <= f else 1 - st.ease((g - f) / B)
        dg = st._show(sc, g)
        at = lambda n: J[n + q].evaluated_get(dg).matrix_world  # noqa: E731, B023
        M = J["spine"].evaluated_get(dg).matrix_world.inverted()
        t = M @ spot - J["shoulder_" + q].location
        D = min(max(t.length, abs(a - b) + 1e-3), (a + b) * 0.995)
        bend = math.acos(max(-1, min(1, (D * D - a * a - b * b) / (2 * a * b))))
        fold = M @ at("elbow_").translation - J["shoulder_" + q].location
        pole = fold - t.normalized() * fold.dot(t.normalized())
        pole = pole if pole.length > 0.04 else st.Vector((0.55 if q == "L" else -0.55, 0.35, -1.0))
        R = (st._frame(t, pole) @ st._frame(st.Vector((0, -b * math.sin(bend), -a - b * math.cos(bend))), st.Vector((0, 0, -a))).transposed()).to_quaternion()
        S0, E0 = (J[n + q].evaluated_get(dg).matrix_basis.to_quaternion() for n in ("shoulder_", "elbow_"))
        todo.append((g, S0.slerp(R, k), E0.slerp(st.Quaternion((1, 0, 0), -bend), k), J["wrist_" + q].evaluated_get(dg).matrix_basis.to_quaternion().slerp(st.Quaternion(), k)))
    for g, *Q in todo:
        for n, r in zip(("shoulder_", "elbow_", "wrist_"), Q):
            J[n + q].rotation_euler = r.to_euler("XYZ", was.get(n, J[n + q].rotation_euler))
            was[n] = J[n + q].rotation_euler.copy()
            J[n + q].keyframe_insert("rotation_euler", frame=g)
    face, hand = V()
    print("주먹을 얼굴에 맞춤 %s %s → %s: 자리를 %.0f cm 옮기고, 손이 얼굴 앞 %.0f cm" % (sid, o, w, go * 100, (hand - spot).length * 100))
    return f, (hand - face).length, q, o


def struck(w, sid, p, n, others, f0):
    """맞는 사람. 때리는 손이 닿는 순간을 찾아 고개가 돌아가고, 몸이 비틀리고, 한 걸음 밀려난다. 힘은 power(0.3~2)"""
    s, c = st.shot(sid), st.CAST[w]
    J, d, hit = c["j"], c["d"], closest(sid, w, others) if others else None
    if hit:
        hit = land(w, sid, hit, D[sid]["people"])
    r, (neck, head) = c["root"], seat_of(p, w, f0)
    x0, y0, yaw = float(p["x"]), float(p["y"]), float(p["yaw"])
    back, side = (-math.sin(math.radians(yaw)), math.cos(math.radians(yaw))), 1
    t0 = float(p.get("start") or 1.0)
    if hit and hit[1] < 0.75:
        t0 = (hit[0] - s["f0"]) / st.T["fps"] + float(p.get("late") or 0)
        o = st.CAST[hit[3]]["root"].evaluated_get(st._show(st._scene(), hit[0])).matrix_world.translation
        v = (x0 - o.x, y0 - o.y)
        k = math.hypot(*v) or 1
        back, side = (v[0] / k, v[1] / k), -1 if hit[2] == "R" else 1      # 상대의 오른손은 내 왼쪽에서 오므로 고개는 오른쪽으로
        print("맞는 순간 %s %s: %.2f초, %s 의 %s손이 %.0f cm 까지" % (sid, w, t0, hit[3], {"L": "왼", "R": "오른"}[hit[2]], hit[1] * 100))
        if hit[1] > 0.32:
            print("알림: %s 의 손이 %s 에게 %.0f cm 모자랍니다. 더 가까이 세우세요" % (hit[3], w, (hit[1] - 0.22) * 100))
    P, base, hip = float(p.get("power") or 1), dict(st.POSES["stand"]), c.get("base", d["hip"])

    def fn(u, t):
        x = t - t0
        snap = st.ease(x, 0, 0.07) * (1 - 0.72 * st.ease(x, 0.16, 1.1)) * P
        body = st.ease(x, 0.01, 0.13) * (1 - 0.66 * st.ease(x, 0.3, 1.5)) * P
        arms = st.ease(x, 0.02, 0.2) * (1 - 0.75 * st.ease(x, 0.35, 1.3)) * P
        flinch = st.ease(x, -0.22, -0.03) * (1 - st.ease(x, 0, 0.12))
        go, foot = 0.34 * P * st.ease(x, 0.03, 0.6), 0.62 * P * st.ease(x, 0.1, 0.46)
        low = 0.03 * flinch + 0.065 * P * st.ease(x, 0.05, 0.4)
        v = plus(base, breath(t, n, 1 + 1.6 * st.ease(x, 0.6, 1.6)), {"neck": [q * (1 - min(1, snap)) for q in neck], "head": [q * (1 - min(1, snap)) for q in head]},
                 {"neck": (-7 * snap - 4 * flinch, 4 * side * snap, 13 * side * snap), "head": (-15 * snap + 5 * flinch, 9 * side * snap, 30 * side * snap),
                  "spine": (-15 * body + 7 * flinch, 5 * side * body, 21 * side * body),
                  "shoulder_L": (-24 * arms - 16 * flinch, -34 * arms, 0), "shoulder_R": (-18 * arms - 16 * flinch, 38 * arms, 0), "elbow_L": (-38 * arms - 34 * flinch, 0, 0), "elbow_R": (-46 * arms - 34 * flinch, 0, 0)})
        J["pelvis"].location = (0, 0, hip - low)
        lift = 0.09 * P * math.sin(math.pi * st.ease(x, 0.1, 0.46))
        st._leg(w, "R" if side < 0 else "L", foot - go, d["ankle"] + lift, 12 * math.sin(math.pi * st.ease(x, 0.1, 0.46)))
        st._leg(w, "L" if side < 0 else "R", -go, d["ankle"])
        v.update({k + q: deg(J[k + q].rotation_euler) for k in ("hip_", "knee_", "ankle_") for q in "LR"})
        v.update(at=(x0 + back[0] * go, y0 + back[1] * go), yaw=yaw, low=low)
        return v
    st.dance(w, sid, fn)


def keyed(w, sid, p, n):
    """직접 정한 동작: keys = [{t: 초, at: [x, y], yaw: 도, low: m, 관절: [앞뒤, 옆, 비틀기]}, …]. 사이는 매끄럽게 이어진다(Claude 가 쓰는 자리)"""
    K = sorted(p["keys"], key=lambda k: k["t"])
    names = {q for k in K for q in k if q not in ("t", "at", "yaw", "low")}
    base = dict(st.POSES["stand"])

    def track(name, other):
        rows = [(float(k["t"]), k[name]) for k in K if name in k]
        return (lambda t: other) if not rows else (lambda t: rows[0][1]) if len(rows) == 1 else (lambda t: st.spline(rows, t, rest=True))
    F = {q: track(q, base.get(q, (0, 0, 0))) for q in names}
    at, yaw, low = track("at", (float(p["x"]), float(p["y"]))), track("yaw", float(p["yaw"])), track("low", 0.0)

    def fn(u, t):
        J = plus({k: v for k, v in base.items() if k not in F}, {q: tuple(F[q](t)) for q in F}, breath(t, n, 0.6))
        return dict(J, at=tuple(at(t))[:2], yaw=yaw(t), low=low(t))
    st.dance(w, sid, fn)


def build():
    st.box("floor", (0, 0, -0.05), (60, 60, 0.1), back=True)
    met = set()
    for sid, s in D.items():
        f0 = st.at(sid, 0)
        for t in s["things"]:
            thing(sid, t)
        for p in s["people"]:                                         # 먼저 모두 자리에 세우고, 걷거나 받아 온 동작을 넣는다
            w, x, y, yaw = p["who"], float(p["x"]), float(p["y"]), float(p["yaw"])
            if w not in met:
                st.person(w, x, y, yaw)
                when = None
            else:
                st.move(w, x, y, yaw, None, f0)
                when = f0
            met.add(w)
            do, end = p.get("do", "stand"), st.shot(sid)["f1"]
            if do == "mocap":
                film(p, sid)
                continue
            st.act(w, None, when, pose="talk" if do == "talk" else "stand", **ZERO)      # 앞 화면의 동작이 남지 않게
            if do == "sit":
                st.sit(w, float(p.get("seat") or 0.45), None, when)
            else:
                st.stand(w, None, when, pose="talk" if do == "talk" else "stand")
            if do != "walk":
                pin(w, f0, end)
            if do == "walk":
                go = float(p.get("go") or 2)
                a = math.radians(yaw)
                st.walk(w, (x, y), (x + math.sin(a) * go, y - math.cos(a) * go), f0, end, coming=True, going=True)
        for n, p in enumerate(s["people"]):                            # 그다음 서로를 보고 움직이는 것
            do = p.get("do", "stand")
            if do in ("stand", "talk", "turn") and not p.get("still"):
                alive(p["who"], sid, p, n, f0)
            elif do == "hit":
                struck(p["who"], sid, p, n, [q["who"] for q in s["people"] if q["who"] != p["who"]], f0)
            elif do == "keys" and p.get("keys"):
                keyed(p["who"], sid, p, n)
            elif p.get("lookat") and do != "mocap" and p["lookat"] != p["who"]:
                st.look(p["who"], p["lookat"], None, f0 if f0 > 1 else None)
        if s.get("code"):                                             # Claude 가 따로 지은 부분(scene/claude_s01.py 의 build(st, sid, s))
            spec = importlib.util.spec_from_file_location("claude_" + sid, os.path.join(st.ROOT, s["code"]))
            more = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(more)
            more.build(st, sid, s)
'''


def save(pid, g):
    with LOCK:
        d = folder(pid)
        old = read_json(os.path.join(d, "graph.json"))
        for s in plan_of(g)["shots"]:                               # 실제 Blender 파일로 정한 화면의 길이는 그 파일이 정한다
            own = real_of(pid, g, s["id"])
            if own:
                s["sec"] = own["sec"]
        same = old is not None and all(old.get(k) == g.get(k) for k in ("nodes", "links", "skip", "title"))
        if old is not None and same and all(old.get(k) == g.get(k) for k in ("engine", "quality", "view", "laid", "hand", "by")):
            g["rev"] = old.get("rev", 0)
            return False
        g.update(saved=time.time(), rev=(old or {}).get("rev", 0) + (0 if same and all((old or {}).get(k) == g.get(k) for k in ("engine", "quality")) else 1))      # 보는 자리만 바뀐 것은 세지 않는다
        write_text(os.path.join(d, "graph.json"), dump(g))
        if not same:
            compile_graph(pid, g)
            return True
        return False


def touched(pid):
    """그래프가 몇 번째로 고쳐졌는가(다른 사람이나 Claude 가 고친 것을 화면이 알아차리게)"""
    p = os.path.join(folder(pid), "graph.json")
    at = os.path.getmtime(p)
    if REV.get(pid, (0, 0))[0] != at:
        REV[pid] = (at, read_json(p, {}).get("rev", 0))
    return REV[pid][1]


REV = {}


# ── 실제 Blender 파일 ── BLOCKOUT 을 웹앱이 다시 만들지 않는다. Blender 에서 직접 작업한 파일을 열어 그 파일의 빛·재질·카메라 그대로 그린 결과만 가져온다.
# 어느 파일인지는 작품 폴더의 links.json 에만 적는다(함께 쓰는 사람에게 이 컴퓨터의 폴더가 보이지 않고, 밖에서 파일을 바꿔 치지 못하게).
def links(pid, new=None):
    p = os.path.join(folder(pid), "links.json")
    with LOCK:
        x = read_json(p, {})
        if new is not None:
            x.update(new)
            write_text(p, dump({k: v for k, v in x.items() if v}))
        return x


def rid_of(g, sid):
    """그 화면의 BLOCKOUT 노드에 적힌 이은 번호. 없으면 None"""
    return ((node_for(g, "block", sid) or {}).get("data", {}).get("real") or {}).get("id")


def real_of(pid, g, sid, raw=False):
    """그 화면에 이은 실제 Blender 파일의 칸. 아직 읽지 않았으면 없음(raw=True 면 읽기 전이라도)"""
    k = rid_of(g, sid)
    x = links(pid).get(k) if k else None
    return x if x and (raw or x.get("file")) else None


def stamp_of(p):
    """파일의 지금 모습(고친 때와 크기). 없으면 빈 글"""
    try:
        q = os.stat(p)
        return "%d-%d" % (q.st_mtime_ns // 10 ** 6, q.st_size)
    except OSError:
        return ""


def cell(x, who):
    """샷 표의 blend 칸(film.py 의 cell_of 와 같은 꼴)"""
    return {"file": x["file"], "scene": x["scene"], "camera": x["camera"], "start": x["start"], "end": x["end"], "fps": x["fps"], "who": {k: v for k, v in x["who"].items() if k in who}}


def tie_real(pid, sid, src, **cut):
    """그 화면의 BLOCKOUT 노드에 Blender 파일을 잇는다(아직 읽지는 않는다). cut = 파일의 한 토막만 쓸 때(camera, start, end)"""
    src = os.path.abspath(src)
    if not src.lower().endswith(".blend") or not os.path.isfile(src):
        raise ValueError("Blender 파일(.blend)을 찾지 못했습니다: %s" % os.path.basename(src))
    with LOCK:
        g = load(pid)
        b = node_for(g, "block", sid)
        if b is None:
            raise ValueError("없는 화면입니다")
        rid = "r%d" % (max([int(k[1:]) for k in links(pid)] or [0]) + 1)
        links(pid, {**{k: None for k in [rid_of(g, sid)] if k}, rid: {"src": src, **({"cut": cut} if cut else {})}})
        b["data"]["real"] = {"id": rid}
        save(pid, g)
        was = os.path.join(folder(pid), "out", "preview", sid + ".mp4")
        if os.path.exists(was):                                      # 앞서 인형으로 지은 미리보기. 새 결과가 나올 때까지 그것이 이 파일의 결과로 보이지 않게
            os.remove(was)


def link_real(pid, sid, src):
    """그 화면의 BLOCKOUT 을 이 Blender 파일로 정하고, 그 결과를 그대로 가져온다"""
    tie_real(pid, sid, src)
    return make_real(pid, [sid])


READ = {}                                                           # 작품 → 마지막으로 읽은 Blender 파일(자리, 모습, 들어 있는 것)


def read_real(pid, sid, now=""):
    """파일을 읽어 길이·카메라·사람을 노드에 맞춘다. now = 지금 열린 Blender 에서 바로 받은 사본(저장하지 않은 것까지)"""
    x = real_of(pid, load(pid), sid, True)
    seen = stamp_of(x["src"])
    if now or READ.get(pid, (0, 0, 0))[:2] != (x["src"], seen):     # 한 파일을 여러 화면으로 나눴으면 한 번만 읽는다
        r = bridge(pid, "blend", src=now or x["src"], of=x["src"])
        if not r["ok"]:
            raise RuntimeError(r["why"])
        READ[pid] = (x["src"], seen if not now else "", r["info"])
    f, cut = json.loads(json.dumps(READ[pid][2])), x.get("cut") or {}
    f.update({k: v for k, v in cut.items() if v})
    if f["cuts"] and not cut:                                        # 카메라가 바뀌는 파일이면 바뀌는 대로 찍는다
        f["camera"] = ""
    f["sec"] = max(1, round((f["end"] - f["start"] + 1) / f["fps"]))
    names = [p["name"] for p in f["people"]]
    with LOCK:
        g = load(pid)
        shot, cast = next(s for s in plan_of(g)["shots"] if s["id"] == sid), people_of(g)
        if not cast and names:                                      # 인물을 아직 안 정한 작품이면 파일 속 사람으로 채운다. 겉모습은 사용자가 적는다
            word = ("man", "other man", "third man", "fourth man")
            cast = [{"id": "abcdefghijklmnop"[i], "name": p["name"], "word": word[i] if i < 4 else "person %d" % (i + 1), "sex": "m", "height": p["height"], "body": "adult", "look": ""} for i, p in enumerate(f["people"][:16])]
            by_type(g, "people")[0]["data"]["list"] = cast
        ids = [p["id"] for p in cast]
        was = {k: v for k, v in (x.get("who") or {}).items() if v in names and k in ids}
        for p in cast:                                              # 이름이 같으면 그 사람, 아니면 차례대로
            if p["name"] in names and p["id"] not in was and p["name"] not in was.values():
                was[p["id"]] = p["name"]
        for k, n in zip([i for i in (shot["who"] or ids) if i not in was], [n for n in names if n not in was.values()]):
            was[k] = n
        shot["who"] = [i for i in ids if i in was] if names else shot["who"]
        links(pid, {rid_of(g, sid): dict(x, **f, who=was, seen=seen, stamp="%s%s" % (seen, " %d" % time.time() if now else ""))})
        save(pid, g)
        compile_graph(pid, g)                                       # 파일만 바뀌면 그래프는 그대로라, 샷 표와 지문은 따로 다시 쓴다
    return f


def make_real(pid, sids, now=""):
    """실제 Blender 파일의 결과를 그대로 가져온다: 읽기 → 그 파일 그대로 그리기 → 실사에 쓸 자리 재기. 여러 화면이면 차례로"""
    g = load(pid)
    for sid in sids:
        x = real_of(pid, g, sid, True)
        links(pid, {rid_of(g, sid): dict(x, tried=stamp_of(x["src"]))})
    one = len(sids) == 1

    def fn(j):
        for i, sid in enumerate(sids):
            j.step(0 if one else i, "" if one else "파일 읽기")
            f = read_real(pid, sid, now)
            for n in f["lost"]:
                j.say("알림: 파일이 부르는 그림이 없습니다: %s" % n)
            if one and asking(real_of(pid, load(pid), sid)):         # 카메라가 여러 번 바뀌는 파일은 그리기 전에 나눌지 묻는다
                j.steps[:] = j.steps[:1]
                return
            M = marks(pid)
            if one:
                j.step(1)
                j.turn = lambda: j.step(2)
            j.film("stage", "preview", "real", sid)
            out_json(pid, "built", {sid: M[sid]})
    return start(pid, "block", sids[0], "%s Blender 결과" % ", ".join(sids), [("Blender 파일 읽기", "5초쯤"), ("그 파일 그대로 그리기", "5초 장면에 1분쯤"), ("실사에 쓸 자리와 뼈대 재기", "15초쯤")] if one else [("%s 가져오기" % s, "1~2분") for s in sids], fn)


def asking(x):
    """컷이 여럿인 파일을 한 화면에 이었는데, 나눌지 통째로 쓸지 아직 정하지 않았는가"""
    return bool(x and len(x.get("cuts") or []) > 1 and not x.get("cut") and not x.get("whole"))


def whole_real(pid, sid):
    """컷이 여럿인 파일을 나누지 않고 한 화면으로 쓴다"""
    links(pid, {rid_of(load(pid), sid): dict(real_of(pid, load(pid), sid), whole=True)})
    return make_real(pid, [sid])


def pair_real(pid, sid, who):
    """파일 속의 누가 어느 인물인지 바꾼다"""
    with LOCK:
        g = load(pid)
        x, ids = real_of(pid, g, sid), [p["id"] for p in people_of(g)]
        names = [p["name"] for p in x["people"]]
        who = {k: v for k, v in who.items() if k in ids and v in names}
        links(pid, {rid_of(g, sid): dict(x, who=who)})
        next(s for s in plan_of(g)["shots"] if s["id"] == sid)["who"] = [i for i in ids if i in who]
        save(pid, g)
        compile_graph(pid, g)

    def fn(j):
        M = marks(pid)
        j.step(0)
        j.film("stage", "real", sid)
        out_json(pid, "built", {sid: M[sid]})
    return start(pid, "block", sid, "%s 사람 잇기" % sid, [("자리와 뼈대 다시 재기", "15초쯤")], fn)


def split_real(pid, sid):
    """카메라가 여러 번 바뀌는 파일을 컷마다 한 화면으로 나눈다"""
    with LOCK:
        g = load(pid)
        x, S = real_of(pid, g, sid), plan_of(g)["shots"]
        if not x or len(x["cuts"]) < 2:
            raise ValueError("카메라가 바뀌는 곳이 없는 파일입니다")
        at = next(i for i, s in enumerate(S) if s["id"] == sid)
        ends = [c["start"] - 1 for c in x["cuts"][1:]] + [x["end"]]
        while len(S) < at + len(x["cuts"]):
            S.append(new_shot(len(S), 4))
        fit_rows(g)
        save(pid, g)
    on = [s["id"] for s in S[at:at + len(ends)]]
    for sid, c, e in zip(on, x["cuts"], ends):
        tie_real(pid, sid, x["src"], camera=c["camera"], start=c["start"], end=e)
    return make_real(pid, on)


def drop_real(pid, sid):
    """실제 Blender 파일과의 연결을 끊는다. 파일은 그대로 있다"""
    with LOCK:
        g = load(pid)
        b = node_for(g, "block", sid)
        k = rid_of(g, sid)
        b["data"].pop("real", None)
        links(pid, {k: None} if k else {})
        save(pid, g)
    return {}


FOLLOWED = {}


def follow_real(pid):
    """이은 파일을 Blender 에서 저장했으면 결과를 다시 가져온다. 화면이 열려 있는 동안 2초에 한 번 본다"""
    if time.time() - FOLLOWED.get(pid, 0) < 2:
        return
    FOLLOWED[pid] = time.time()
    g, late = load(pid), []
    for sid in order_of(g):
        x = real_of(pid, g, sid, True)
        now = stamp_of(x["src"]) if x else ""
        if now and now not in (x.get("seen"), x.get("tried")) and time.time() - os.path.getmtime(x["src"]) > 1.5:      # 저장이 끝난 뒤에
            late.append(sid)
    if late:
        try:
            make_real(pid, late)
        except ValueError:                                          # 앞의 것을 아직 그리는 중. 끝나면 다시 본다
            for sid in late:
                links(pid, {rid_of(g, sid): dict(real_of(pid, g, sid, True), tried="")})



# ── 어디까지 왔는가 ──
def out_json(pid, name, new=None):
    """작품의 out/ 에 두는 작은 기록. built = 지은 화면과 그때의 지문, chosen = 화면마다 고른 영상"""
    p = os.path.join(folder(pid), "out", name + ".json")
    with LOCK:
        x = read_json(p, {})
        if new:
            x.update(new)
            write_text(p, dump(x))
    return x


def marks(pid):
    """화면마다 BLOCKOUT 을 정하는 것(길이, 사람, 자리와 동작, 물건, 카메라)의 지문. 다른 화면을 고쳐도 그대로다"""
    return read_json(os.path.join(folder(pid), "scene", "marks.json"), {})


def fresh(pid):
    """지금 그래프 그대로 지어 둔 화면"""
    B = out_json(pid, "built")
    return [s for s, m in marks(pid).items() if B.get(s) == m]


def status(pid):
    x, M, R, C, g = bridge(pid, "status", fresh=fresh(pid)), marks(pid), results(pid), out_json(pid, "chosen"), load(pid)
    for sid, s in x["shots"].items():
        if s["built"] and lonely(g, sid):
            s["bad"].append("카메라가 걷는 사람을 따라가는데 지나가는 물건이 거의 없습니다. 제자리에서 걷는 것처럼 보이니, 무대에서 걷는 길을 따라 가로등이나 나무를 세워 주세요")
        shot = next((r for r in reversed(R) if r["sid"] == sid and r["kind"] == "photo"), {})
        last = {r["key"].split("_", 1)[1]: r.get("mark") for r in R if r["sid"] == sid and r["kind"] == "photo"}      # 사진마다 마지막으로 그린 것의 지문
        if any(last.get(k) == M.get(sid) for k in s["photos"]):      # 첫 사진은 지금 것인데 끝 사진만 예전 글로 그린 것이면, 빠진 사진으로 본다
            s["photos"] = {k: "" if k in last and last[k] != M.get(sid) else f for k, f in s["photos"].items()}
        clip = next((r for r in R if r["kind"] == "clip" and r["file"] == C.get(sid)), {})
        s.update(chosen=C.get(sid, ""), photos_old=bool(shot) and shot.get("mark") != M.get(sid), clip_old=bool(clip) and clip.get("mark") != M.get(sid))
        own = real_of(pid, g, sid, True)
        if own:                                                     # 실제 Blender 파일: 이름과 그 안에서 찾은 것. 파일의 자리는 알리지 않는다
            now = stamp_of(own["src"])
            s["real"] = dict({k: own.get(k) for k in ("people", "who", "sec", "fps", "engine", "camera", "cameras", "cuts", "lost", "whole")}, name=os.path.basename(own["src"]), read=bool(own.get("file")), size="%s×%s" % (own.get("width"), own.get("height")), frames=(own.get("end") or 0) - (own.get("start") or 1) + 1,
                             gone=not now, late=bool(now and now != own.get("seen")), ask=asking(own))
    F = [x["film"]] + [f for sid, s in x["shots"].items() for f in (s["preview"], s["clip"], *s["blocks"], *s["photos"].values(), "out/look/%s-look.png" % sid)]
    at = {f: os.path.join(folder(pid), f) for f in F if f}
    x["air"] = ambience(g)
    x["v"] = {f: round(os.path.getmtime(p) * 10) for f, p in at.items() if os.path.exists(p)}      # 같은 이름으로 새로 쓰는 파일의 판. 화면은 바뀐 것만 다시 부른다
    return x


def lonely(g, sid):
    """걷는 사람을 카메라가 따라가는데 길에 지나가는 것이 없는가"""
    b = (node_for(g, "block", sid) or {}).get("data", {})
    p = next((p for p in (b.get("stage") or {}).get("people", []) if p.get("do") == "walk" and float(p.get("go") or 2) > 2), None)
    return bool(p and (b.get("camera") or {}).get("follow")) and sum(math.hypot(t["x"] - p["x"], t["y"] - p["y"]) < float(p.get("go") or 2) + 8 and t["kind"] != "wall" for t in (b.get("stage") or {}).get("things", [])) < 3


def approve(pid, what, on, said):
    g = load(pid)
    big = "block" in what and any(real_of(pid, g, s) for s in on or order_of(g))      # 직접 만든 Blender 파일은 수십 MB 라, 서버에 저장하는 것은 승인한 뒤에 따로 한다
    r = bridge(pid, "approve", what=what, on=on, said=said, fresh=fresh(pid), later=big)
    if r["ok"] and big and not any(j.pid == pid and j.kind == "keep" and j.state == "run" for j in Job.every.values()):
        def keep(j):
            j.step(0)
            j.film("keep")
        start(pid, "keep", "", "Blender 파일 서버에 저장", [("똑같은 것이 있는지 보고 올리기", "10~40초")], keep)
    return r


# ── 부르기 ──
def ends(g):
    """BLOCKOUT 을 따라가지 않는 로컬 모델을 고른 화면 → {화면: 모델 카드}. 첫 사진과 끝 사진 사이를 스스로 채우는 모델이라, 카메라가 움직여도 끝 사진이 있어야 한다"""
    out = {}
    for n in by_type(g, "real"):
        e = n["data"].get("engine") or g.get("engine") or "comfy"
        if e != "comfy":
            try:
                card, m = local.card(e, "draft", comfy)
            except (KeyError, StopIteration, ValueError, TypeError):
                continue
            if not m["follow"]:
                out[n["data"]["sid"]] = card
    return out


def bridge(pid, do, /, **k):
    """작품 폴더의 film.py 를 불러 답을 받는다(bridge.py). 멈춘 까닭은 그대로 돌려준다"""
    current(pid)
    if do in ("status", "approve", "frames", "photo"):
        k["models"] = ends(load(pid))
    r = subprocess.run([PY, os.path.join(HERE, "bridge.py"), folder(pid), do], input=json.dumps(k, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONUTF8="1", COMFYUI_URL=base()), timeout=300, **HIDE)
    m = re.search(r"^@@(.*)$", r.stdout, re.M)
    if not m:
        raise RuntimeError((r.stderr or r.stdout).strip()[-1200:] or "도구가 답하지 않았습니다")
    out = json.loads(m[1])
    out["log"] = r.stdout[:m.start()].strip()[-4000:]
    return out


SHELF = os.path.join(HERE, "동작보관함")


def library():
    """동작 보관함: 한 번 받은 동작 파일을 모아 두고 모든 작품에서 다시 쓴다 → 이름들"""
    return sorted(os.path.splitext(f)[0] for f in os.listdir(SHELF) if f.lower().endswith((".fbx", ".bvh"))) if os.path.isdir(SHELF) else []


def motion_look(pid, rel, at=None):
    """동작 파일(fbx·bvh)을 회색 대역으로 그려 본다 → 움직임(mp4)과 한 순간의 자세(png). 초를 안 정하면 팔다리를 가장 크게 뻗은 순간"""
    d, exe = folder(pid), bridge(pid, "blender").get("exe")
    if not exe:
        raise RuntimeError("Blender 를 찾지 못했습니다. 설치한 뒤 다시 해 주세요")
    name = os.path.splitext(rel)[0] + "_미리보기"
    r = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "1", "-P", os.path.join(HERE, "motion_look.py"), "--", os.path.join(d, "tools"), os.path.join(d, rel), os.path.join(d, name)] + ([str(at)] if at else []),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240, **HIDE)
    m = re.search(r"^@@(.*)$", r.stdout, re.M)
    if r.returncode or not m:
        raise RuntimeError("동작 파일을 읽지 못했습니다: " + (r.stderr or r.stdout).strip()[-400:])
    return dict(json.loads(m[1]), pic=name + ".png", clip=name + ".mp4")


def comfy(path, data=None, timeout=20):
    q = urllib.request.Request(base() + path, data=json.dumps(data).encode() if data is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(q, timeout=timeout) as r:
        b = r.read()
    return json.loads(b) if b.strip() else {}


PHOTO = threading.Lock()
GPU = threading.Semaphore(2)                                        # 여럿이 함께 쓰는 GPU 라, 이 웹앱의 작업은 한 번에 둘까지만 줄을 세운다


class Stop(Exception):
    pass


class Job:
    """뒤에서 도는 일 하나. 화면은 steps 와 log 를 읽어 보여 준다"""
    every, lock, n = {}, threading.Lock(), 0

    def __init__(self, pid, kind, sid, title, plan):
        with Job.lock:
            Job.n += 1
            self.id = "j%d" % Job.n
            Job.every[self.id] = self
        self.pid, self.kind, self.sid, self.title = pid, kind, sid, title
        self.steps = [{"name": n, "about": s, "state": "wait"} for n, s in plan]
        self.log, self.state, self.t0, self.t1, self.error, self.wait, self.now, self.prompts, self.proc, self.dead, self.turn = [], "run", time.time(), None, "", "", "", [], None, False, None

    def view(self):
        return {"id": self.id, "kind": self.kind, "sid": self.sid, "title": self.title, "steps": self.steps, "state": self.state, "sec": round((self.t1 or time.time()) - self.t0), "error": self.error, "wait": self.wait, "now": self.now, "log": self.log[-14:]}

    def step(self, i, now_=""):
        """i 번째 일을 시작한다. now_ = 지금 하는 일을 더 자세히(사진 여러 장을 차례로 그릴 때)"""
        now, self.now = time.time(), now_
        for k, s in enumerate(self.steps):
            if s["state"] == "run" and k != i:
                s["state"], s["took"] = "done", round(now - s["t"])
        if i < len(self.steps):
            self.steps[i].update(state="run", t=now)

    def say(self, text):
        for x in str(text).splitlines():
            if x.strip():
                self.log.append(x.rstrip()[:400])

    def run(self, *cmd, quiet=False):
        """작품 폴더에서 명령을 돌리고 나오는 글을 바로바로 옮긴다"""
        if self.dead:
            raise Stop()
        q = subprocess.Popen([PY, *cmd], cwd=folder(self.pid), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1", COMFYUI_URL=base()), **(HIDE or {"start_new_session": True}))
        self.proc, out = q, []
        for x in q.stdout:
            out.append(x)
            m = re.match(r"그대로 그리는 중 (\d+)/(\d+)", x)
            if m:                                                   # 몇 장째인지는 글이 아니라 지금 하는 일에
                self.now = "%s / %s장" % m.groups()
                continue
            if x.startswith("그대로 그림") and self.turn:
                self.turn()
            if not quiet:
                self.say(x)
        q.wait()
        self.proc = None
        if self.dead:
            raise Stop()
        if q.returncode:
            raise RuntimeError("".join(out).strip()[-1500:])
        return "".join(out)

    def film(self, *a, **k):
        current(self.pid)
        return self.run(os.path.join("tools", "film.py"), *a, **k)

    def cancel(self):
        self.dead = True
        if self.prompts:
            try:
                comfy("/queue", {"delete": self.prompts})
                now = {x[1] for x in comfy("/queue").get("queue_running", [])}
                if now & set(self.prompts):                          # 도는 것은 내 작업일 때만 멈춘다
                    comfy("/interrupt", {"prompt_id": next(iter(now & set(self.prompts)))})
            except (OSError, ValueError):
                pass
        if self.proc and os.name == "nt":                            # 그 안에서 부른 Blender 까지 함께 끈다
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, **HIDE)
        elif self.proc:
            os.killpg(self.proc.pid, signal.SIGKILL)

    def gpu(self, *names):
        """만들어 둔 작업을 서버의 대기열에 넣고 끝날 때까지 기다려 결과를 받는다 → 받은 파일 이름"""
        self.wait = "앞의 작업을 기다리는 중"
        while not GPU.acquire(timeout=1):
            if self.dead:
                raise Stop()
        try:
            return self.sent(*names)
        finally:
            GPU.release()

    def sent(self, *names):
        d, mine, files = folder(self.pid), [], []
        for n in names:
            g = read_json(os.path.join(d, "out", "jobs", n + ".json"))
            if g is None:
                raise RuntimeError("만들어 둔 작업이 없습니다: " + n)
            try:
                r = comfy("/prompt", {"prompt": g, "client_id": "blockout-" + self.id}, 60)
            except urllib.error.HTTPError as e:
                raise RuntimeError("GPU 서버가 작업을 받지 않았습니다: " + e.read().decode("utf-8", "replace")[:700])
            mine.append(r["prompt_id"])
            self.prompts.append(r["prompt_id"])
        left, bad, done = set(mine), [], {}
        while left:
            if self.dead:
                raise Stop()
            time.sleep(1.5)
            try:
                q = comfy("/queue")
                run, wait = [x[1] for x in q.get("queue_running", [])], [x[1] for x in q.get("queue_pending", [])]
                self.wait = "만드는 중" if left & set(run) else "앞에 %d건" % max(1, min((wait.index(x) for x in left if x in wait), default=0) + len(run)) if left & set(wait) else "만드는 중"
                for x in list(left - set(run) - set(wait)):
                    h = comfy("/history/" + x, timeout=60).get(x)
                    s = (h or {}).get("status") or {}
                    if h and (h.get("outputs") or s.get("completed") or s.get("status_str") == "error"):
                        left.discard(x)
                        done[x] = [i for o in (h.get("outputs") or {}).values() for k in ("images", "gifs", "videos", "audio") for i in o.get(k) or [] if isinstance(i, dict) and i.get("type", "output") == "output"]
                        bad += [m[1] for m in s.get("messages") or [] if m[0] == "execution_error"]
            except (OSError, ValueError) as e:
                self.wait = "GPU 서버를 다시 부르는 중 (%s)" % str(e)[:60]
                time.sleep(3)
        self.wait = ""
        if bad:
            raise RuntimeError("만들다가 멈췄습니다: %s %s" % (bad[0].get("node_type", ""), str(bad[0].get("exception_message", ""))[:500]))
        for x in mine:
            files += self.fetch(done[x])
        if not files:
            raise RuntimeError("결과 파일을 받지 못했습니다. GPU 서버의 결과 폴더를 확인하세요")
        self.say("받음: " + ", ".join(files))
        return files

    def fetch(self, items):
        """내 작업의 결과만 받는다(함께 도는 다른 작업과 섞이지 않게). 도구의 장부(out/got.txt)에도 적어 두 번 받지 않게 한다"""
        out = os.path.join(folder(self.pid), "out")
        at = lambda name: os.path.join(out, "raw", name)  # noqa: E731
        os.makedirs(at(""), exist_ok=True)
        with LOCK:                                                  # 같은 이름이 있으면 번호를 올린다. 한 작업의 것은 함께 올려 짝(사진과 그 배경)이 어긋나지 않게
            for up in range(1000):
                names = [re.sub(r"_(\d{5})(_?\.\w+)$", lambda m: "_%05d%s" % (int(m[1]) + up, m[2]), i["filename"]) for i in items]      # noqa: B023
                names = names if up == 0 or names != [i["filename"] for i in items] else ["%d_%s" % (up, n) for n in names]
                if not any(os.path.exists(at(n)) for n in names):
                    break
            for i, n in zip(items, names):
                open(at(n), "wb").close()
                with open(os.path.join(out, "got.txt"), "a", encoding="utf-8", newline="\n") as f:
                    f.write("%s/%s\n" % ((i.get("subfolder") or "").replace("\\", "/"), i["filename"]))
        for i, n in zip(items, names):
            q = urllib.parse.urlencode({"filename": i["filename"], "subfolder": i.get("subfolder", ""), "type": i.get("type", "output")})
            with urllib.request.urlopen(base() + "/view?" + q, timeout=300) as r, open(at(n), "wb") as f:
                shutil.copyfileobj(r, f)
        return names


def start(pid, kind, sid, title, plan, fn):
    if any(j.pid == pid and j.state == "run" and (j.kind == kind and j.sid == sid or kind == "block" == j.kind) for j in Job.every.values()):
        raise ValueError("같은 일이 이미 돌고 있습니다")
    j = Job(pid, kind, sid, title, plan)

    def go():
        try:
            fn(j)
            j.step(len(j.steps))
            j.state = "done"
        except Stop:
            j.state, j.error = "stop", "멈췄습니다"
        except Exception as e:                                      # noqa: BLE001  화면에 까닭을 보여 준다
            j.state, j.error = ("stop", "멈췄습니다") if j.dead else ("error", str(e) or traceback.format_exc()[-800:])      # 멈추라고 해서 끊긴 것은 잘못이 아니다
            for s in j.steps:
                if s["state"] == "run":
                    s["state"] = "error"
        j.t1 = time.time()
    threading.Thread(target=go, daemon=True).start()
    return j


# ── 만들기 ──
def results(pid):
    return read_json(os.path.join(folder(pid), "out", "results.json"), [])


def add_result(pid, **k):
    with LOCK:
        R = results(pid)
        R.append(dict(at=time.time(), **k))
        write_text(os.path.join(folder(pid), "out", "results.json"), dump(R))


def film_keys(pid, sid):
    """그 화면에 묶을 사진들의 이름: s01_first, s01_m1, …, s01_last"""
    return bridge(pid, "frames", sid=sid)["frames"]


def make_look(pid, sid, n=2, seed=None):
    seed = seed or int(time.time()) % 90000 + 1

    def fn(j):
        j.step(0)
        j.film("look", sid, "n=%d" % n, "seed=%d" % seed)
        j.step(1)
        for f in j.gpu("look_" + sid):
            add_result(pid, sid=sid, kind="look", file="out/raw/" + f)
    return start(pid, "look", sid, "%s 기준 이미지" % sid, [("작업 만들기", "3초"), ("그리기", "20~50초")], fn)


def make_face(pid, who, n=3, seed=None):
    """인물의 얼굴 후보. 고른 얼굴이 모든 화면의 사진에 쓰인다"""
    seed = seed or int(time.time()) % 90000 + 1
    p = next(p for p in people_of(load(pid)) if p["id"] == who)

    def fn(j):
        j.step(0)
        j.film("ref", who, "n=%d" % n, "seed=%d" % seed)
        j.step(1)
        for f in (f for f in j.gpu("ref_" + who) if not re.search(r"_M_\d{5}", f)):      # 함께 나온 오린 자리는 pick 이 짝을 찾아 쓴다
            add_result(pid, sid=who, kind="face", file="out/raw/" + f)
    return start(pid, "face", who, "%s 얼굴" % (p.get("name") or who), [("작업 만들기", "3초"), ("그리기", "15~40초")], fn)


def choose_face(pid, who, file, own=False, said=""):
    """그 사람의 기준 그림을 정한다. own = 직접 넣은 사진(고치지 않고 그대로)"""
    r = bridge(pid, "face", who=who, file=os.path.join(folder(pid), file), own=own, said=said or "이 얼굴로 (웹앱에서 고름)")
    if r["ok"]:
        with LOCK:
            g = load(pid)
            for p in people_of(g):
                if p["id"] == who:
                    p["pic"], p["front"] = file, "out/ref/%s-front.png" % who
            save(pid, g)
    return r


def make_block(pid, sid):
    g = load(pid)
    own = [s for s in order_of(g) if real_of(pid, g, s, True)]
    if sid in own:
        return make_real(pid, [sid])

    def fn(j):
        M, on = marks(pid), [sid] if sid else [s for s in order_of(g) if s not in own]
        j.step(0)
        j.film("stage", "build", "guides", *on)
        j.step(1)
        j.film("stage", "preview", *on)
        out_json(pid, "built", {k: m for k, m in M.items() if k in on})
    return start(pid, "block", sid, "%s BLOCKOUT" % (sid or "모든 화면"), [("Blender 로 짓고 검사하기", "10초쯤"), ("움직임 그리기", "10~30초")], fn)


_pick = lambda *x: {"type": "string", "enum": list(x)}  # noqa: E731
SEEN = {"type": "object", "required": ["people", "place", "hands", "faces", "mood", "strange", "why"], "properties": {"people": {"type": "integer"}, "place": _pick("yes", "roughly", "no"), "hands": _pick("fine", "broken", "not visible"), "faces": _pick("fine", "broken", "not visible"),
        "mood": _pick("yes", "no"), "strange": _pick("no", "yes"), "why": {"type": "string"}}}
MOMENT = {"first": "the very first moment, before the action happens", "last": "the very last moment, after the action has happened"}
LOOKAT = """Picture 1 is the grey 3D layout of one moment of a film shot: %s. Picture 2 is the photo that was made for exactly this moment. What happens during the whole shot: %s The photo shows only this one moment. There must be exactly %d people%s.
Answer only what you can really see in Picture 2.
people = the number of people.
place = do the people stand where they stand in Picture 1, about as large and in about the same pose: yes, roughly, no.
hands = fine, broken (extra, missing or melted fingers, a hand without an arm), not visible.
faces = fine, broken (melted, doubled, or a head much too big or too small for the body), not visible.
mood = do the faces fit the scene: yes, no (for example somebody smiles or grins in a fight).
strange = yes only when a thing grows out of a person, a second outline or ghost surrounds a person, or somebody floats above the ground; otherwise no. A blurred background is intended.
why = in Korean, one short sentence: what is wrong and where in the picture. Empty when everything is fine."""
WRONG = {"place": {"no": (7, "자리나 자세가 BLOCKOUT 과 다르게 보임")}, "hands": {"broken": (5, "손이 이상함")}, "faces": {"broken": (4, "얼굴이 이상함")}, "mood": {"no": (6, "표정이 장면과 맞지 않음")}, "strange": {"yes": (5, "사람 둘레에 이상한 것이 있음")}}      # 답 → (많아야 몇 점, 알릴 말). 7점 아래면 다시 그린다. 자리와 크기는 pick 이 숫자로 재므로 여기서는 알리기만 한다


def points(r, n):
    """답을 점수로. 점수까지 맡기면 멀쩡한 사진에 보기로 든 잘못을 그대로 베껴 써 낮게 준다. 정해진 항목만 답하게 하고 점수는 여기서 매긴다"""
    out = weigh(r, WRONG, 9 if r["place"] == "yes" else 8)
    if int(r["people"]) != n:
        out = {"score": 3, "problems": ["사람 수가 %s명입니다(있어야 할 수 %d명)" % (r["people"], n)] + out["problems"]}
    return out


def judge(pid, sid, key):
    """만든 사진을 GPU 서버의 그림 보는 모델에게 보여 주고 잘못을 찾게 한다 → {score, problems} 또는 None(모델에 닿지 않음)"""
    import ai                                                       # ai 가 engine 을 부르므로 쓸 때 부른다
    d, g = folder(pid), load(pid)
    s, P = next(s for s in plan_of(g)["shots"] if s["id"] == sid), {p["id"]: p for p in people_of(g)}
    F = read_json(os.path.join(d, "out", "guide", "facts.json"), {}).get(sid, {}).get(key.split("_", 1)[1], {})
    who = [P[w].get("word") or w for w in s["who"] if w in F and w in P]
    block = os.path.join(d, "out", "guide", key + "_block.png")
    try:
        return points(ai.pick_json(ai.ask(LOOKAT % (MOMENT.get(key.split("_", 1)[1], "a moment in the middle of the action"), s.get("act") or s.get("see") or "", len(who), ": " + ", ".join(who) if who else ""), "You are a strict film supervisor who checks pictures. Answer with one JSON object only.",
                                          image=[block, os.path.join(d, "out", "ok", key + ".png")], length=300, heat=0.0, shape=SEEN, big=True)), len(who))
    except (RuntimeError, ValueError, OSError, KeyError, TypeError):
        return None


HEAD = {"type": "object", "required": ["looks", "hair", "same", "neck"], "properties": {"looks": {"type": "string", "enum": ["left", "right", "camera", "away"]}, "hair": {"type": "string", "enum": ["same", "longer", "shorter", "other colour", "other style"]}, "same": {"type": "integer"}, "neck": {"type": "integer"}}}
HEADS = """Picture 1 is a portrait of an actor. Picture 2 is a crop of a film frame in which the %s in the middle must be that actor.
looks = to which side of Picture 2 the nose points: left, right, camera (straight at us) or away (we see the back of the head). hair = the hair of Picture 2 against Picture 1: same, longer (it reaches the shoulders or neck although it does not in Picture 1), shorter, other colour, other style; wet hair is still the same hair. same = 0 to 10, is it the same face. neck = 0 to 10, does the head sit naturally on the neck and shoulders, right size, no seam."""


def turned_as(f, looks):
    """그림 속 얼굴이 BLOCKOUT 에서 잰 쪽을 보고 있는가. f = 잰 값(angle 0 = 카메라를 봄, side = 화면의 어느 쪽)"""
    a, side = f["angle"], f["side"]
    return looks == side and a > 12 and a < 165 or looks == "camera" and a < 50 or looks == "away" and a > 100


def pick_heads(pid, sid, key, rank, strict=True):
    """얼굴 후보를 재어 둔 차례대로 그림 보는 모델에게 보여 주고, 같은 얼굴·같은 머리 모양·BLOCKOUT 과 같은 쪽인 것을 사람마다 하나 고른다.
    rank = [(사람, 파일, 어긋남)] → (붙일 파일들, 맞는 후보가 없는 사람들) 또는 None(모델에 닿지 않음)"""
    import ai
    d, P, F = folder(pid), {p["id"]: p for p in people_of(load(pid))}, read_json(os.path.join(folder(pid), "out", "guide", "facts.json"), {})[sid][key.split("_", 1)[1]]
    take, lack = [], []
    for w in dict.fromkeys(r[0] for r in rank):
        got = []
        for _, f, bad in (r for r in rank if r[0] == w and not r[2]):
            try:
                r = ai.pick_json(ai.ask(HEADS % (P[w].get("word") or "person"), "You compare pictures exactly. Answer with one JSON object only.", image=[os.path.join(d, "out", "tmp", w + "-portrait.png"), os.path.join(d, "out", "raw", f)], length=120, heat=0.0, shape=HEAD, big=True))
                hair, same, neck = r["hair"], int(r["same"]), int(r["neck"])
            except RuntimeError:
                return None
            except (ValueError, KeyError, TypeError, OSError):
                continue
            if same >= 6 and neck >= 5 and turned_as(F[w], r["looks"]):
                got.append((same + neck / 2 - (0 if hair == "same" else 2 if hair == "other style" else 6), f, same >= 7 and hair in ("same", "other style")))
                if hair == "same" and same >= 8:
                    break                                           # 넉넉히 맞으면 나머지는 보지 않는다
        got = [g for g in got if g[2] or not strict]
        if got:
            take.append(max(got)[1])
        elif strict or F[w]["angle"] <= 100 and F[w]["head_h"] >= 0.09:      # 멀거나 뒤쪽에서 본 얼굴은 두 번 해도 안 맞으면 그냥 둔다
            lack.append(w)
    return take, lack


PAIR = {"type": "object", "required": ["person", "clothes", "hair", "stain", "place", "why"], "properties": {"person": _pick("same", "other"), "clothes": _pick("same", "other"), "hair": _pick("same", "other"), "stain": _pick("none or in both", "only in one"), "place": _pick("same", "other"), "why": {"type": "string"}}}
PAIRS = """Picture 1 and Picture 2 are the first and the last frame of one continuous film shot of %g seconds, filmed in one take. In between: %s The camera may have moved%s. People may have moved, turned their head and changed their expression; that is planned.
person = are they the same people: same, other. clothes = the same kind and colour of clothes: same, other. hair = the same length and colour: same, other; wet or messy hair is the same hair.
stain = blood, a wound or dirt that is clearly visible in only one of the two pictures: only in one; otherwise none or in both.
place = %s Small things (a logo, a number plate, puddles, reflections, rain, leaves, blur, distant lights) never count.
why = in Korean, one short sentence about the worst difference and where it is. Empty when everything is the same."""
APART = {"person": {"other": (5, "다른 사람처럼 보임")}, "clothes": {"other": (5, "옷이 다름")}, "hair": {"other": (6, "머리 길이나 색이 다름")}, "stain": {"only in one": (6, "피나 얼룩이 한쪽에만 있음")}, "place": {"other": (6, "뒤의 장소가 다름")}}


def weigh(r, table, best=9):
    """정해진 항목의 답 → {score, problems}"""
    hit = [table[k][r[k]] for k in table if r.get(k) in table[k]]
    why = str(r.get("why") or "").strip()[:90]
    return {"score": min([best] + [h[0] for h in hit]), "problems": [h[1] for h in hit] + ([why] if hit and why else [])}


def steady_view(mark):
    """처음과 끝에 카메라가 거의 같은 곳을 보는가(1.5 m, 25도 안). mark = Blender 에서 잰 순간들: 카메라 자리 3, 보는 쪽 3, …"""
    try:
        a, b = [[float(v) for v in r.split(",")[:6]] for r in (mark.split(";")[0], [r for r in mark.split(";") if r][-1])]
        return math.dist(a[:3], b[:3]) < 1.5 and sum(x * y for x, y in zip(a[3:], b[3:])) > math.cos(math.radians(25))
    except (ValueError, IndexError):
        return True


def pair(pid, sid, a, b):
    """같은 화면의 처음과 끝 사진이 한 번에 찍은 것처럼 이어지는가 → {score, problems} 또는 None"""
    import ai
    d, s = folder(pid), next(s for s in plan_of(load(pid))["shots"] if s["id"] == sid)
    calm = steady_view(read_json(os.path.join(d, "out", "guide", "facts.json"), {}).get(sid, {}).get("mark", ""))
    try:
        r = ai.pick_json(ai.ask(PAIRS % (s["sec"], s.get("act") or s.get("see") or "", " a little" if calm else " far, so the place behind them is another part of the same location",
                                         "do the large things right behind them (a building, a lamp, a tree, the kind of car) belong to the same place: same, other." if calm else "always answer same."), "You are a continuity supervisor. Answer with one JSON object only.",
                                image=[os.path.join(d, "out", "ok", k + ".png") for k in (a, b)], length=250, heat=0.0, shape=PAIR, big=True))
        return weigh(r, APART)
    except (RuntimeError, ValueError, OSError, KeyError, TypeError):
        return None


WATCHED = {"type": "object", "required": ["problems", "score"], "properties": {"problems": {"type": "array", "items": {"type": "string"}}, "score": {"type": "integer"}}}
WATCH = """Picture 1 shows eight moments of the grey 3D layout of one film shot, in time order: left to right, then the lower row. Picture 2 shows the same eight moments of the finished shot. The shot: %s
Compare moment by moment like a strict film supervisor. problems = clearly visible mistakes in Picture 2, in Korean, each one short, with the moment (1 to 8): a person appears, disappears or turns into somebody else; the face, hair or clothes change; an arm, hand or leg melts, doubles or bends the wrong way; a building, car or object changes its shape or jumps; %s a flat strip, seam or text. Grey figures of Picture 1 are only a layout: that they look different is no mistake. Empty list when there is none.
score = 0 to 10 overall."""


def moments_of(src, dst):
    """영상의 여덟 순간을 한 장에(위 넷, 아래 넷)"""
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", src], capture_output=True, text=True, **HIDE).stdout.strip(", \r\n") or 1)
    pick = "+".join("eq(n\\,%d)" % round(i * (n - 1) / 7) for i in range(8))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf", "select='%s',scale=480:-2,tile=4x2:padding=6" % pick, "-frames:v", "1", dst], check=True, **HIDE)
    return dst


def watch(pid, sid, follow=True):
    """만든 영상을 BLOCKOUT 과 나란히 보여 주고 잘못을 찾게 한다 → 알릴 말 목록. 다시 만들지는 않는다(오래 걸리는 일이라 사람이 정한다)"""
    import ai
    d = folder(pid)
    s = next(s for s in plan_of(load(pid))["shots"] if s["id"] == sid)
    try:
        P = [moments_of(os.path.join(d, "out", a, sid + ".mp4"), os.path.join(d, "out", "tmp", "%s_%s_8.png" % (sid, a))) for a in ("preview", "ok")]
        same = "the movement is not the movement of Picture 1 at that moment;" if follow else "(this shot was made freely from its first and last picture, so other positions and another timing than in Picture 1 are no mistake);"
        r = ai.pick_json(ai.ask(WATCH % (s.get("act") or s.get("see") or "", same), "You are a strict film supervisor who checks shots. Answer with one JSON object only.", image=P, length=400, heat=0.1, shape=WATCHED, big=True))
        bad = [str(x)[:90] for x in r.get("problems") or []][:4]
        return ["AI 가 본 잘못: " + x for x in bad] if bad and int(r.get("score", 5)) < 8 else ["AI 확인: %d점, 큰 잘못 없음" % int(r.get("score", 8))]
    except (RuntimeError, ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError):
        return []


def make_photos(pid, sid, quality, seed=None, tries=None):
    """BLOCKOUT 의 자리 그대로 사진을 그리고 → 기준 이미지의 빛과 색을 입히고 → 인물의 얼굴을 맞추고 → 그림 보는 모델이 확인한다. 잘못이 크면 다른 씨앗으로 다시 그린다(본편 두 번, 초안 한 번까지).
    확인은 다 그린 뒤에 한꺼번에 한다. 그림 모델과 글 모델이 GPU 하나를 번갈아 쓰기 때문이다"""
    seed, final = seed or int(time.time()) % 90000 + 1, quality == "final"
    tries = tries or (3 if final else 2)

    def fn(j):
        j.wait = "앞 화면의 사진을 기다리는 중"
        while not PHOTO.acquire(timeout=1):                         # 사진은 한 화면씩. 여러 화면이 번갈아 가면 모델을 바꿔 읽느라 모두 느려진다
            if j.dead:
                raise Stop()
        try:
            j.wait = ""
            draw(j)
        finally:
            PHOTO.release()

    def draw(j):
        d = folder(pid)
        j.step(0)
        if not os.path.exists(os.path.join(d, "out", "guide", sid + "_first_set.json")):      # 예전 도구로 지은 장면이면 안내 그림만 다시. 어느 사진을 묶을지도 여기서 잰 값으로 정한다
            j.film("stage", "guides", sid)
        mark, F = marks(pid).get(sid), film_keys(pid, sid)
        at = lambda k: os.path.join(d, "out", "ok", k + ".png")  # noqa: E731
        t0 = F[0]
        done = {r["key"] for r in results(pid) if r["sid"] == sid and r["kind"] == "photo" and r.get("mark") == mark and r["quality"] == quality and os.path.exists(at(r["key"]))}
        F = [k for k in F if k not in done] or F                   # 모델을 바꿔 끝 사진이 더 있어야 하는 때처럼, 빠진 것만 그린다. 다 있으면 모두 새로 그린다
        os.makedirs(os.path.join(d, "out", "takes"), exist_ok=True)
        todo, rounds, got = list(F), [], {}
        for t in range(tries):
            say = lambda n: "%s%d/%d번째 사진" % ("다시 그리기 · " if t else "", n + 1, len(todo))  # noqa: E731, B023
            for n, k in enumerate(todo):                            # 이미 고른 그림도 새로 그린다. 그리는 모델과 고치는 모델을 번갈아 읽지 않게 같은 일끼리 묶는다
                j.step(0, say(n))
                for more in (0, 31, 62):
                    j.film("snap", k, "steps=%d" % (30 if final else 8), "seed=%d" % (seed + 101 * t + more), "n=1", "model=" + ("realmove" if final else "draft"))
                    raw = [f for f in j.gpu("snap_" + k) if "-bg_" not in f and "-man_" not in f]      # 함께 나온 사람 없는 배경과 사람 윤곽은 pick 이 짝을 찾아 쓴다
                    if "대역보다" not in j.film("pick", "%s=%s" % (raw[-1], k), quiet=True):
                        break
                    j.say("%s: 사람이 대역과 다른 크기나 자리에 그려져 다시 그립니다" % k)
            for n, k in enumerate(todo):
                j.step(1, say(n))
                if "다듬을 것이 없습니다" not in j.film("tone", k, "seed=%d" % seed):
                    j.film("tone", k, *j.gpu("tone_" + k))
            lost, more = {}, list(todo)
            for once in (0, 50):                                     # 맞는 후보가 없는 사진만 한 번 더
                heads = {}
                for n, k in enumerate(more):
                    j.step(2, "%s · 후보 그리기%s" % (say(todo.index(k)), " 한 번 더" if once else ""))
                    if "맞출 얼굴이 없습니다" not in j.film("face", k, "seed=%d" % (seed + once), *(["who=" + ",".join(lost[k])] if once else [])):
                        heads[k] = j.gpu("face_" + k)
                for k, files in heads.items():
                    j.step(2, say(todo.index(k)) + " · 같은 사람인지 확인")
                    rank = [(w, f, bool(x)) for w, f, x in re.findall(r"후보: (\S+) (\S+) \d+( 어긋남)?", j.film("face", k, *files, "rank=1"))]
                    r = pick_heads(pid, sid, k, rank, strict=not once)
                    take, lost[k] = (files, []) if r is None else r
                    if take:
                        j.film("face", k, *take)
                    if lost[k]:
                        j.say("%s: %s 의 얼굴은 맞는 후보가 없었습니다" % (k, ", ".join(lost[k])))
                more = [k for k in heads if lost[k]]
                if not more:
                    break
            for k in todo:                                           # 얼굴을 가까이 잡은 화면은 맨 마지막에 배경만 렌즈처럼 흐린다
                if "흐릴 것이 없습니다" not in j.film("focus", k):
                    j.film("focus", k, *j.gpu("focus_" + k))
                got[k] = {"file": "out/takes/%s_%d_%d.png" % (k, seed, t + 1), "seen": None}
                shutil.copyfile(at(k), os.path.join(d, got[k]["file"]))
            j.step(3, "사진 %d장" % len(todo))
            for k in todo:
                r = got[k]["seen"] = judge(pid, sid, k)
                if r is None:
                    break
                if lost.get(k):
                    r["score"], r["problems"] = min(r["score"], 6), ["얼굴을 기준 그림과 맞추지 못함"] + r["problems"]
                if k != t0:
                    q = pair(pid, sid, t0, k)
                    if q and q["score"] < 7:
                        r["score"], r["problems"] = min(r["score"], 6), ["첫 사진과 다름: " + x for x in q["problems"]] + r["problems"]
                j.say("%s 를 살펴봄: %d점%s" % (k, r["score"], " · " + ", ".join(r["problems"]) if r["problems"] else ""))
            rounds.append({k: dict(v) for k, v in got.items()})
            bad = [k for k in F if (got[k]["seen"] or {"score": 9})["score"] < 7]
            if not bad:
                break
            todo = list(F) if F[0] in bad else bad                   # 첫 사진이 바뀌면 뒤의 사진도 거기에 맞춰 다시
        good = lambda r: [(v["seen"] or {"score": 9})["score"] for v in r.values()]  # noqa: E731
        best = max(rounds, key=lambda r: (min(good(r)), sum(good(r))))
        for k in F:
            if best[k]["file"] != got[k]["file"]:                   # 다시 그린 것보다 앞의 것이 나았다
                shutil.copyfile(os.path.join(d, best[k]["file"]), at(k))
                j.film("pick", "%s=%s" % (os.path.join("out", "takes", os.path.basename(best[k]["file"])), k), quiet=True)
            add_result(pid, sid=sid, kind="photo", file=best[k]["file"], key=k, quality=quality, mark=mark, seen=best[k]["seen"])
    return start(pid, "photo", sid, "%s 사진" % sid, [("자리대로 그리기", "본편 1분, 초안 20초쯤"), ("이음새 지우고 빛 맞추기", "15초쯤"), ("얼굴 맞추기", "한 사람에 10초쯤"), ("AI 가 살펴보기", "10~30초")], fn)


def make_video(pid, sid, model, quality, seed=None):
    """승인한 사진과 BLOCKOUT 으로 영상을 만든다. model = local.MODELS 의 id"""
    seed, t = seed or int(time.time()) % 90000 + 1, time.time()
    card, m = local.card(model, quality, comfy)
    sec = next(s["sec"] for s in plan_of(load(pid))["shots"] if s["id"] == sid)
    if m["most"] and sec > m["most"]:
        raise ValueError("%s 는 한 화면에 %d초까지입니다(이 화면은 %d초). 길이 제한이 없는 Wan 2.1 VACE 를 고르거나 화면을 나눠 주세요" % (m["name"], m["most"], sec))
    b = node_for(load(pid), "block", sid)["data"]
    if not m["follow"] and travels(b.get("camera") or {}, (b.get("stage") or {}).get("people", [])):
        raise ValueError("%s 는 BLOCKOUT 의 움직임을 따라가지 않아, 걷는 사람을 따라가는 카메라에는 맞지 않습니다. ComfyUI 나 'BLOCKOUT 따라감'이 적힌 모델을 골라 주세요" % m["name"])
    finish = m["finish"] and quality == "final"
    lack = [q for q in film_keys(pid, sid) if not os.path.exists(os.path.join(folder(pid), "out", "ok", q + ".png"))]
    if lack:
        raise ValueError("%s 의 %s 사진이 아직 없습니다.%s '빠진 사진 만들기'를 눌러 주세요" % (sid, "·".join({"first": "첫", "last": "끝"}.get(q.split("_", 1)[1], "가운데") for q in lack), "" if m["follow"] else " %s 는 BLOCKOUT 을 따라가지 않아 끝 사진도 씁니다." % m["name"]))
    k = max(1, math.ceil(sec / 5))
    plan = [("BLOCKOUT 을 넘길 영상으로" if m["follow"] else "작업 만들기", "10초쯤" if m["follow"] else "3초"), ("영상 만들기", ("%d~%d분" % (6 * k, 8 * k) if quality == "final" else "%d분쯤" % (2 * k)) if m["id"] == "vace" else "처음이면 모델 읽기까지")]
    if finish:
        plan.append(("실사로 마감하고 키우기", "%d~%d분" % (3 * k, 4 * k)))
    plan.append(("길이 맞추고 검사하기", "10초쯤"))
    if not m["sound"]:
        plan.append(("화면에 맞는 소리 만들기", "%d초쯤" % (30 * max(1, math.ceil(sec / 10)))))
    plan.append(("AI 가 살펴보기", "10~20초"))

    def fn(j):
        d, mark = folder(pid), marks(pid).get(sid)
        j.step(0)
        j.film("video", sid, "seed=%d" % seed, "model=" + card)
        j.step(1)
        got = [f for f in j.gpu("video_" + sid) if f.endswith((".mp4", ".webm", ".mov"))]
        if not got:
            raise RuntimeError("영상 파일이 나오지 않았습니다. 워크플로우의 저장 노드를 확인해 주세요")
        src = got[-1:]
        if finish:
            j.step(2)
            j.film("finish", sid, src[0], "seed=%d" % seed, "model=" + card)
            src = [f for f in j.gpu("finish_" + sid) if f.endswith(".mp4")]      # 긴 화면은 조각으로 나온다. take 가 이어 붙인다
        j.step(2 + finish)
        out = j.film("take", sid, *src, "model=" + card)
        src = src[0] if len(src) == 1 else sid + "-joined.mp4"
        if not m["sound"]:                                          # 소리를 못 만들어도 영상은 남긴다
            j.step(3 + finish)
            try:
                j.film("foley", sid, "seed=%d" % seed)
                j.film("foley", sid, *[f for f in j.gpu("foley_" + sid) if f.endswith(".mp4")])
            except RuntimeError as e:
                j.say("소리를 만들지 못해 소리 없이 둡니다: " + str(e)[-300:])
        j.step(len(plan) - 1)
        seen = watch(pid, sid, m["follow"])
        keep = "out/takes/%s_%s_%s_%d.mp4" % (sid, m["id"], quality, int(t))
        os.makedirs(os.path.join(d, "out", "takes"), exist_ok=True)
        shutil.copyfile(os.path.join(d, "out", "ok", sid + ".mp4"), os.path.join(d, keep))
        add_result(pid, sid=sid, kind="clip", engine=m["id"], name=m["name"], quality=quality, card=card, file=keep, src=src, seed=seed, mark=mark, took=round(time.time() - t),
                   notes=seen + ([x.strip(" -") for x in re.findall(r"(?m)^  - .*$", out)] or re.findall(r"블록아웃 따라가기: .*", out)))
        out_json(pid, "chosen", {sid: keep})
    return start(pid, "video", sid, "%s 영상 · %s" % (sid, m["name"]), plan, fn)


def make_many(pid, what, sids, quality, model=lambda sid: "vace"):
    """여러 화면을 한 번에. 서버의 GPU 는 함께 쓰는 것이라 한 번에 둘까지만 줄을 세운다"""
    return [(make_photos(pid, s, quality) if what == "photo" else make_video(pid, s, model(s), quality)).id for s in sids]


def choose_photo(pid, sid, key, file):
    """앞서 그린 사진 가운데 하나로 되돌린다"""
    r = next(x for x in results(pid) if x["kind"] == "photo" and x["file"] == file and x["key"] == key)
    out = bridge(pid, "photo", key=key, file=os.path.join(folder(pid), file))
    if out["ok"]:
        add_result(pid, **{k: v for k, v in r.items() if k != "at"})
    return out


def choose_clip(pid, sid, file):
    """만들어 둔 것 가운데 하나를 그 화면의 완성본으로"""
    d = folder(pid)
    r = next(x for x in results(pid) if x["kind"] == "clip" and x["file"] == file and x["sid"] == sid)
    shutil.copyfile(os.path.join(d, r["file"]), os.path.join(d, "out", "ok", sid + ".mp4"))
    os.utime(os.path.join(d, "out", "ok", sid + ".mp4"))
    out_json(pid, "chosen", {sid: file})
    return bridge(pid, "took", sid=sid, file=r["src"], model=r["card"])


AIRS = [r"\b(rain|drizzle|downpour)", r"\b(wind|breeze)", r"\b(waves|sea|surf|river|stream|waterfall)\b", r"\b(traffic|city hum|city noise)", r"\b(crickets|cicadas|insects)", r"\b(birds|birdsong)", r"\b(crackling|campfire|fireplace)", r"\b(crowd|chatter|murmur)", r"\b(air conditioner|ventilation|refrigerator)"]


def ambience(g):
    """모든 화면에 함께 나오는 바탕 소리(비, 바람, 차 소리) → 영어 글. 한 화면이라도 없으면 다른 장소로 보고 깔지 않는다"""
    S, out = plan_of(g)["shots"], []
    for pat in AIRS:
        if S and all(re.search(pat, " ".join(str(s.get(k) or "") for k in ("sound", "place", "act")), re.I) for s in S):
            said = [x.strip() for s in S for x in re.split(r"[,;.]", str(s.get("sound") or "")) if re.search(pat, x, re.I)]
            out += [max(said, key=len)] if said else []
    return ", ".join(dict.fromkeys(out[:3]))


def make_film(pid):
    """화면들을 잇는다. 소리는 화면마다 따로 만든 것이라, 비처럼 계속 나는 소리는 한 번 길게 만들어 처음부터 끝까지 이어 깐다"""
    g, d = load(pid), folder(pid)
    said = next((n["data"].get("bed") for n in by_type(g, "review")), None)
    words, old = ambience(g) if said is None else str(said).strip(), read_json(os.path.join(d, "scene", "bed.json"), {})
    new = bool(words) and (old.get("words") != words or not os.path.exists(os.path.join(d, old.get("file") or "없음")))
    plan = ([("이어지는 바탕 소리 만들기", "30초쯤")] if new else []) + [("잇고 소리 맞추고 검사하기", "20초쯤")]

    def fn(j):
        if new:
            j.step(0)
            try:
                j.film("bed", words, "seed=%d" % (int(time.time()) % 90000 + 1))
                j.film("bed", words, *[f for f in j.gpu("bed") if f.endswith(".mp4")])
            except RuntimeError as e:
                j.say("바탕 소리를 만들지 못해 깔지 않습니다: " + str(e)[-300:])
        elif not words and old.get("file"):
            j.film("bed", "없음")
        j.step(len(plan) - 1)
        j.film("join")
    return start(pid, "join", "", "이어 붙이기", plan, fn)
