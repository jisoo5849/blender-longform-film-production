# -*- coding: utf-8 -*-
"""연출안: 인물과 샷 표, 화면마다의 자리·동작·카메라를 한 덩어리의 JSON 으로 다룬다.
GPU 서버의 AI 초안, Claude 가 넣은 것(studio.py), 채팅에서 받아 붙여 넣은 것이 모두 apply() 하나로 노드에 들어간다. 넣기 전에 꼴을 확인해, 쓸 수 없는 값은 빼고 무엇을 뺐는지 알려 준다."""
import difflib
import json
import math
import os
import re
import shutil

import engine as E

DO = ("auto", "stand", "sit", "talk", "walk", "turn", "hit", "mocap", "keys")
SIZES = ("close", "chest", "medium", "full", "wide")
THINGS = {"box": (1, 1, 1), "wall": (6, 0.2, 2.6), "chair": (0.5, 0.5, 0.9), "table": (1.2, 0.8, 0.75), "car": (1.8, 4.5, 1.5), "tree": (3, 3, 5), "lamp": (0.6, 0.6, 5), "stairs": (1.6, 2.4, 1.4), "cyl": (0.5, 0.5, 2.5), "ball": (0.5, 0.5, 0.5)}      # 무대에 놓는 것과 처음 크기(가로·깊이·높이 m). 화면(app.js 의 THINGS)과 같다
MOVES = {"push": (-30, 30), "slide": (-30, 30), "rise": (-10, 40), "orbit": (-720, 720), "shake": (0, 3), "roll": (-60, 60), "lens2": (14, 200)}      # 숫자로 적는 카메라 움직임
WORDS = ("see", "know", "feel", "why", "act", "sound", "place", "light", "pose")
JOINTS = {"spine", "neck", "head"} | {j + "_" + q for q in "LR" for j in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")}


def number(x, other, lo, hi):
    try:
        x = float(x)
        return min(hi, max(lo, x)) if x == x else other
    except (TypeError, ValueError):
        return other


def text(x, n=700):
    """모델이 꼴의 설명('English: …')까지 옮겨 적는 일이 있어 뗀다"""
    return re.sub(r"^(?:English|Korean|한국어|영어)\s*[:：]\s*", "", str(x or "").strip())[:n]


def plain(x, deep=0):
    """그대로 넘기는 값(카메라 길 같은 것)은 숫자·짧은 글·그 묶음만"""
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, (int, float)):
        return x if x == x and abs(x) < 1e6 else 0
    if isinstance(x, str):
        return re.sub(r"[^\w .,_-]", "", x)[:60]
    if isinstance(x, (list, tuple)) and deep < 4:
        return [plain(v, deep + 1) for v in x[:400]]
    if isinstance(x, dict) and deep < 4:
        return {str(k)[:30]: plain(v, deep + 1) for k, v in list(x.items())[:60] if re.match(r"^[\w.]+$", str(k))}
    return None


def shelf(words):
    """동작 보관함에서 이름이 비슷한 동작 파일의 이름. 없으면 빈 글"""
    w = set(re.findall(r"[a-z]+", str(words).lower()))
    F = E.library()
    best = max(((difflib.SequenceMatcher(None, str(words).lower(), n.lower()).ratio() + 0.5 * bool(w and w >= set(re.findall(r"[a-z]+", n.lower()))), n) for n in F), default=(0, ""))
    return best[1] if best[0] > 0.72 else ""


def camera(c, who, say):
    """카메라 값 고르기"""
    c, out = c if isinstance(c, dict) else {}, {}
    p3 = lambda v: [number(q, 0, -500, 500) for q in v[:3]] if isinstance(v, (list, tuple)) and len(v) >= 3 else None  # noqa: E731
    if p3(c.get("eye")) and p3(c.get("look")):
        out.update(mode="free", eye=p3(c["eye"]), look=p3(c["look"]))
    else:
        out.update(size=c.get("size") if c.get("size") in SIZES else "medium", side=round(number(c.get("side"), -30, -180, 180)))
        on = c.get("on")
        out["on"] = on if on in who or on == "all" else "all" if len(who) > 1 else who[0] if who else ""
        if number(c.get("up"), 0, -3, 30):
            out["up"] = number(c.get("up"), 0, -3, 30)
    if c.get("lens"):
        out["lens"] = round(number(c["lens"], 35, 14, 200))
    for k in E.MOVES:
        if k in c and c[k] not in (None, "", 0, False):
            v = number(c[k], 0, *MOVES[k]) if k in MOVES and not isinstance(c[k], (list, dict)) else plain(c[k])
            if k in ("follow", "aim") and not isinstance(v, (dict, list)):
                v = True if v is True or v == "all" or v in who else None
            if v not in (None, 0):
                out[k] = v
    for k in set(c) - set(out) - set(E.MOVES) - {"eye", "look", "size", "side", "on", "up", "lens", "mode"}:
        say("모르는 카메라 값을 뺐습니다: " + str(k)[:30])
    return out


def person(p, ids, say):
    """BLOCKOUT 의 한 사람: 자리, 보는 쪽, 하는 일"""
    q = {"who": p["who"], "x": round(number(p.get("x"), 0, -200, 200), 2), "y": round(number(p.get("y"), 0, -200, 200), 2), "yaw": round(number(p.get("yaw"), 0, -360, 360))}
    do = str(p.get("do") or "auto").lower()
    if do == "motion":                                              # 동작 이름으로: 보관함에 있으면 그 파일, 없으면 동작 노드가 찾을 말로 남긴다
        words = text(p.get("motion"), 40)
        name = p.get("shelf") if p.get("shelf") in E.library() else shelf(words)
        q.update({"shelf": name} if name else {}, search=words)
        do = "mocap" if name else "auto"
        if not name:
            say("동작 파일이 필요합니다: %s 의 '%s'. 동작 노드에서 Mixamo 를 열어 받아 주세요" % (p["who"], words))
    q["do"] = do if do in DO else "stand"
    if p.get("lookat") in ids and p["lookat"] != p["who"]:
        q["lookat"] = p["lookat"]
    for k, lo, hi in (("start", 0, 3600), ("skip", 0, 600), ("speed", 0.1, 4), ("go", 0.2, 200), ("seat", 0.1, 1.5), ("away", -120, 120), ("take", 0.1, 20), ("power", 0.2, 2.5), ("late", -1, 1)):
        if p.get(k) not in (None, ""):
            q[k] = round(number(p[k], 0, lo, hi), 2)
    for k in ("mirror", "loop", "stay", "still"):
        if p.get(k):
            q[k] = True
    if p.get("aim") is False:
        q["aim"] = False
    if isinstance(p.get("file"), str) and re.match(r"^refs/[^/\\]+\.(fbx|bvh)$", p["file"], re.I):
        q["file"] = p["file"]
    if do == "keys":
        K = [{k: plain(v) for k, v in x.items() if k in ("t", "at", "yaw", "low") or k in JOINTS} for x in p.get("keys") or [] if isinstance(x, dict) and "t" in x]
        if len(K) > 1:
            q["keys"] = K
        else:
            q["do"] = "stand"
            say("keys 에는 때(t)가 적힌 자세가 둘 이상 있어야 합니다: " + p["who"])
    return q


def wayside(p, kind="lamp", side=2.5, every=3.2):
    """걷는 사람의 길을 따라 양쪽에 줄지어 놓는 물건들. 카메라가 사람을 따라갈 때 지나가는 것이 없으면 제자리에서 걷는 것처럼 보인다"""
    a, go, out = math.radians(p.get("yaw", 0)), float(p.get("go") or 2), []
    (w, d, h), ahead, right = THINGS[kind], (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))      # 앞쪽, 그 왼손 쪽
    for i in range(-3, int(go / every) + 4):
        for k in (-1, 1):
            if kind in ("lamp", "tree") and (i + (k > 0)) % 2:      # 큰 것은 엇갈려 하나씩
                continue
            out.append({"kind": kind, "x": round(p["x"] + ahead[0] * i * every + right[0] * k * side, 2), "y": round(p["y"] + ahead[1] * i * every + right[1] * k * side, 2), "z": 0, "w": w, "d": d, "h": h, "yaw": 0})
    return out


def row_kind(place):
    """장소의 말에 어울리는, 길가에 줄지어 있을 만한 것"""
    t = str(place).lower()
    return "tree" if re.search(r"forest|park|field|wood|mountain|snow|garden|countryside|orchard", t) else "cyl" if re.search(r"corridor|hall|station|subway|lobby|museum|temple|indoor|interior|warehouse", t) else "lamp"


def clean(d, old, secs):
    """연출안을 확인해 노드에 넣을 꼴로. old = 지금 인물들, secs = 지금 정해 둔 초. 돌려줌: (고친 연출안, 알릴 것)"""
    if not isinstance(d, dict) or not isinstance(d.get("shots"), list) or not d["shots"]:
        raise ValueError("연출안에 shots(화면 목록)가 없습니다")
    notes, out = [], {}
    say = lambda t: t in notes or notes.append(t)  # noqa: E731
    P, was = [], {p["id"]: p for p in old}
    for i, p in enumerate([p for p in d.get("people") or [] if isinstance(p, dict)][:16]):
        k = str(p.get("id") or "").lower()
        k = k if re.match(r"^[a-z][a-z0-9]{0,7}$", k) and k not in [x["id"] for x in P] else "abcdefghijklmnop"[i]
        tall = number(p.get("height"), 1.7, 0.3, 12)
        P.append({**{q: v for q, v in was.get(k, {}).items() if q in ("pic", "front")}, "id": k, "from": str(p.get("id") or k), "name": text(p.get("name"), 20) or "인물 %d" % (i + 1), "word": text(p.get("word"), 40) or "person", "sex": "f" if str(p.get("sex", "")).lower().startswith("f") else "m",
                  "height": round(tall, 2), "body": p["body"] if p.get("body") in ("adult", "child", "pillar") else "child" if tall < 1.45 else "adult", "look": text(p.get("look"))})
    P = P or [dict(p, **{"from": p["id"]}) for p in old]
    ids = {p.pop("from"): p["id"] for p in P}
    ids.update({p["id"]: p["id"] for p in P})
    out["people"], out["shots"] = P, []
    for i, s in enumerate([s for s in d["shots"] if isinstance(s, dict)][:400]):
        q = E.new_shot(i, max(1, round(number(s.get("sec"), secs[i] if i < len(secs) else 4, 1, 3600))))
        q.update({k: s[k] if k in ("place", "light") and isinstance(s.get(k), dict) and plain(s[k]) else text(s.get(k)) for k in WORDS})
        for k in ("place", "light"):
            if isinstance(q[k], dict):
                q[k] = {str(a)[:8]: text(b) for a, b in q[k].items()}
        stage = s.get("stage") if isinstance(s.get("stage"), dict) else {}
        M = [dict(p, who=ids[str(p.get("who"))]) for p in s.get("people") or stage.get("people") or [] if isinstance(p, dict) and str(p.get("who")) in ids]
        for p in M:
            if str(p.get("lookat")) in ids:
                p["lookat"] = ids[str(p["lookat"])]
        q["who"] = [ids[w] for w in dict.fromkeys(map(str, s.get("who") or [p["who"] for p in M])) if w in ids]
        c = dict(s["camera"]) if isinstance(s.get("camera"), dict) else {}
        for k in ("on", "follow", "aim"):
            c[k] = ids.get(c[k], c[k]) if isinstance(c.get(k), str) else c.get(k)
        cam = camera(c, q["who"], say)
        T = []
        for t in (s.get("things") or stage.get("things") or [])[:200]:
            if not isinstance(t, dict) or t.get("kind") not in THINGS:
                say("무대에 놓을 수 없는 물건을 뺐습니다: %s" % text((t or {}).get("kind") if isinstance(t, dict) else t, 30))
                continue
            w0, d0, h0 = THINGS[t["kind"]]
            T.append({"id": "t%d" % (len(T) + 1), "kind": t["kind"], **{k: round(number(t.get(k), v, lo, hi), 2) for k, v, lo, hi in (("x", 0, -300, 300), ("y", 0, -300, 300), ("z", 0, -5, 60), ("w", w0, 0.05, 200), ("d", d0, 0.05, 200), ("h", h0, 0.05, 100), ("yaw", 0, -360, 360))},
                      **({"of": t["of"]} if t.get("of") in q["who"] else {})})
        people = [person(p, q["who"], say) for p in M if p["who"] in q["who"]]
        far = next((p for p in people if p["do"] == "walk" and p.get("go", 2) > 2), None)
        if far and cam.get("follow") and sum(math.hypot(t["x"] - far["x"], t["y"] - far["y"]) < far.get("go", 2) + 8 and t["kind"] != "wall" for t in T) < 3:
            if d.get("dress"):                                      # 내장 AI 의 초안에는 저절로 세우고, 사람이나 Claude 가 짠 것에는 알려만 준다
                T += [dict(t, id="t%d" % (len(T) + n + 1)) for n, t in enumerate(wayside(far, row_kind(q["place"])))]
            else:
                say("%s: 카메라가 걷는 사람을 따라가는데 지나가는 물건이 거의 없습니다. 길을 따라 가로등이나 나무를 세우지 않으면 제자리에서 걷는 것처럼 보입니다" % q["id"])
        q["stage"], q["block"] = {"people": people, "things": T}, cam
        q["camera"] = {k: v for k, v in cam.items() if k in ("size", "side", "up", "lens")}
        out["shots"].append(q)
    for k, ok in (("ratio", E.RATIO), ("look", E.LOOKS)):
        if d.get(k) in ok:
            out[k] = d[k]
    for k in ("style", "film", "story"):
        if d.get(k):
            out[k] = text(d[k], 6000)
    return out, notes


def bring(d, name):
    """보관함의 동작 파일을 작품의 refs/ 로 → refs/이름"""
    src = next(os.path.join(E.SHELF, f) for f in os.listdir(E.SHELF) if os.path.splitext(f)[0] == name)
    rel = "refs/" + re.sub(r"[^\w.가-힣]+", "_", os.path.basename(src))
    if not os.path.exists(os.path.join(d, rel)):
        os.makedirs(os.path.join(d, "refs"), exist_ok=True)
        shutil.copyfile(src, os.path.join(d, rel))
    return rel


def apply(pid, d, by=""):
    """연출안을 작품의 노드에 넣는다. 승인은 하지 않는다. 돌려줌: 알릴 것들"""
    with E.LOCK:
        g = E.load(pid)
        P, home = E.plan_of(g), E.folder(pid)
        x, notes = clean(d, E.people_of(g), [s["sec"] for s in P["shots"]])
        P.update({k: x[k] for k in ("ratio", "look", "style", "film") if k in x})
        E.by_type(g, "people")[0]["data"]["list"] = x["people"]
        if x.get("story") and not any(n["data"].get("text", "").strip() for n in E.by_type(g, "scenario")):
            E.by_type(g, "scenario")[0]["data"]["text"] = x["story"]
        P["shots"] = [{k: v for k, v in s.items() if k not in ("stage", "block")} for s in x["shots"]]
        now = sum(s["sec"] for s in P["shots"])
        if P.get("total") and now != P["total"]:
            notes.append("화면을 모두 더하면 %d초입니다. 정하신 총 재생 시간은 %d초입니다" % (now, P["total"]))
        E.fit_rows(g)
        for s in x["shots"]:
            b, R = E.node_for(g, "block", s["id"]), E.refs_for(g, s["id"])
            b["data"].update(camera=s["block"], stage=s["stage"])
            move = R["motion"][0]["data"] if R["motion"] else None
            for p in s["stage"]["people"]:
                word = p.pop("search", "")
                if p.get("shelf"):
                    p["file"] = bring(home, p["shelf"])
                    if move is not None and all(i.get("file") != p["file"] for i in move["items"]):
                        move["items"].append({"file": p["file"], "name": p.pop("shelf") + ".fbx", "kind": "move"})
                    p.pop("shelf", None)
                elif word and move is not None:
                    move["search"] = word
            for k in E.KINDS:                                       # 비어 있는 레퍼런스 칸은 연출안의 글대로 두고, 나중에 그림이나 글을 넣으면 그것을 따른다
                for n in R[k]:
                    if not n["data"].get("items") and not n["data"].get("text", "").strip() and not n["data"].get("say", "").strip():
                        n["data"]["ai"] = True
        g["by"] = {"who": by, "t": E.time.time(), "notes": notes}
        E.save(pid, g)
    return notes


def current(pid):
    """지금 노드에 들어 있는 것을 연출안의 꼴로(Claude 가 읽고 고칠 때)"""
    g = E.load(pid)
    P = E.plan_of(g)
    out = {"id": pid, "title": g.get("title", ""), "ratio": P.get("ratio"), "look": P.get("look"), **{k: P[k] for k in ("total", "style", "film") if P.get(k)}, "story": "\n\n".join(n["data"].get("text", "") for n in E.by_type(g, "scenario")).strip(), "people": E.people_of(g), "shots": []}
    for s in P["shots"]:
        b, R = (E.node_for(g, "block", s["id"]) or {}).get("data", {}), E.refs_for(g, s["id"])
        st = E.stage_of(g, s["id"], [w for w in s.get("who", []) if w in [p["id"] for p in out["people"]]])
        out["shots"].append({**{k: v for k, v in s.items() if k != "camera"}, "camera": b.get("camera") or s.get("camera") or {}, "people": st["people"], "things": st["things"],
                             "refs": {k: [{q: i[q] for q in ("file", "link", "note", "at", "pic") if i.get(q)} for n in R[k] for i in n["data"].get("items", [])] + [{"text": t} for n in R[k] for t in (n["data"].get("say") or n["data"].get("text"),) if t] for k in E.KINDS}})
    return out


# ── Claude 에게 부탁할 글 ──
GUIDE = """연출안의 꼴(JSON 하나). 화면마다 하나의 사건을 보여 주고, 화면들이 차례로 쌓여 결정적인 순간에 닿게 짜 주세요.

{"look": "real | semi | anime", "ratio": "16:9 | 9:16 | 1:1",
 "people": [{"id": "a", "name": "짧은 한국어 이름표", "word": "man(영어 보통 명사. 두 사람이면 서로 다르게)", "sex": "m | f", "height": 1.8, "look": "영어로: 나이, 머리, 얼굴, 위에서 신발까지 옷"}],
 "shots": [{"sec": 3,
   "see": "한국어: 관객이 보는 것 한 문장", "know": "한국어: 그래서 알게 되는 것", "feel": "한국어: 느낌", "why": "한국어: 왜 이 크기·각도·움직임인가",
   "place": "영어: 이 화면에 보이는 장소만. 재질, 날씨, 무엇이 어디에", "light": "영어: 빛이 오는 곳과 색", "pose": "영어: 사람마다 자세와 표정. a: both fists clenched, jaw tight; b: chin up -> eyes wide, mouth open (화살표 뒤는 화면이 끝날 때. 고개를 어디로 돌렸는지는 적지 않음. teeth bared 는 웃는 얼굴로 나오니 jaw clenched, brows drawn together 로)", "act": "영어: 화면 안에서 일어나는 일 한두 문장", "sound": "영어: 나는 소리",
   "camera": {"on": "a 또는 all", "size": "close 얼굴 | chest 가슴 위 | medium 허리 위 | full 온몸 | wide 넓게", "side": -60, "up": 0, "lens": 40, "push": 0.5},
   "people": [{"who": "a", "x": -0.5, "y": 0, "yaw": 90, "do": "motion", "motion": "cross punch", "start": 0.4}, {"who": "b", "x": 0.5, "y": 0, "yaw": -90, "do": "hit", "lookat": "a"}],
   "things": [{"kind": "car", "x": 1.6, "y": 3.4, "yaw": 78}]}]}

자리: 바닥은 x(오른쪽)·y(먼 쪽), 미터. yaw 0 = 보는 사람 쪽(-y)을 봄, 90 = 오른쪽(+x)을 봄, -90 = 왼쪽, 180 = 먼 쪽.
카메라 side: 그 사람의 정면이 0, 그 사람의 왼쪽이 +90, 오른쪽이 -90, 뒤가 180. 여러 사람이면 people 의 첫 사람이 기준. up = 눈높이에서 위(+)·아래(-) m.
카메라 움직임: push 다가가기(m, 음수면 물러나기) · slide 오른쪽으로 · rise 위로 · orbit 둘레 돌기(도) · roll 기울이기 · shake 손떨림(0~2) · lens2 끝 렌즈 · follow true 걷는 사람 따라가기 · aim true 사람을 계속 보기. 직접 놓으려면 "eye": [x,y,z], "look": [x,y,z], 움직이려면 "eye2", "look2" 또는 "path": [[초,x,y,z], …].
do: stand 서 있기 · talk 말하기 · sit 앉기(seat 높이) · walk 앞으로 걷기(go m) · turn 다른 데를 보다가 고개를 돌림(start 초, take 걸리는 초, away 처음 고개 각도) · hit 같은 화면의 다른 사람에게 맞음(닿는 순간은 저절로 찾음, power 0.3~2) · motion 동작 파일(motion 에 영어 이름. 보관함: %(shelf)s. 없는 것은 Mixamo 에서 받도록 안내됨) · keys 직접 정한 동작.
keys: [{"t": 초, "at": [x, y], "yaw": 도, "low": 낮춘 m, "spine|neck|head|shoulder_L|shoulder_R|elbow_L|elbow_R|hip_L|hip_R|knee_L|knee_R": [앞뒤, 옆, 비틀기] 도}, …]. 앞으로 숙이기(spine·neck·head)와 무릎 굽히기는 +, 팔과 다리를 앞으로 들기와 팔꿈치 굽히기는 -.
things 의 kind: %(things)s (w 가로 · d 깊이 · h 높이 m 로 크기를 바꿀 수 있음).
지킬 것: 마주 선 두 사람은 모든 화면에서 같은 쪽에서 찍기. 두 사람이 닿거나 싸우는 화면에는 둘 다 넣고, 때리는 사람은 motion, 맞는 사람은 hit. 가까이 서는 거리는 1.0 m 안팎. 화면마다 크기나 각도를 바꾸기. 장소의 첫 화면은 넓게. 걷는 사람을 따라가는(follow) 화면에는 길을 따라 lamp·tree·cyl 을 3 m 마다 줄지어 놓기(없으면 제자리걸음처럼 보임). 카메라에 보이지 않는 것은 적지 않기."""


def guide():
    return GUIDE % {"shelf": ", ".join(E.library()) or "비어 있음", "things": ", ".join(THINGS)}


def request(pid):
    """claude.ai 같은 채팅에 붙여 넣을 글"""
    g = E.load(pid)
    P, story = E.plan_of(g), "\n\n".join(n["data"].get("text", "").strip() for n in E.by_type(g, "scenario")).strip()
    who = E.people_of(g)
    return "\n".join(x for x in (
        "당신은 경험 많은 영화 감독이자 촬영 감독입니다. 아래 이야기를 Blender BLOCKOUT 으로 짓고 실사 영상으로 만들 연출안으로 짜 주세요. 답은 설명 없이 JSON 하나만 주세요.", "",
        "# 이야기 (제가 쓴 그대로입니다. 고치지 마세요)", story or "(아직 비어 있음)", "",
        "# 화면", "모두 %d개: %s" % (len(P["shots"]), ", ".join("%s %d초" % (s["id"], s["sec"]) for s in P["shots"])), "총 재생 시간 %d초. 제가 정한 시간이니, 화면 수나 길이를 바꾸더라도 모두 더한 시간은 이대로 지켜 주세요." % P["total"] if P.get("total") else None, "비율 %s, 화풍 %s" % (P.get("ratio"), E.LOOKS.get(P.get("look"), E.LOOKS["real"])[0]), "",
        ("# 나오는 사람 (이 id 와 겉모습을 그대로 쓰기)\n" + json.dumps([{k: p.get(k) for k in ("id", "name", "word", "sex", "height", "look")} for p in who], ensure_ascii=False) + "\n") if who else "", "# " + guide()) if x is not None)


def read(text_):
    """붙여 넣은 답에서 JSON 을 꺼낸다"""
    import ai
    try:
        return ai.pick_json(text_)
    except ValueError:
        raise ValueError("붙여 넣은 글에서 연출안(JSON)을 찾지 못했습니다. { 로 시작해 } 로 끝나는 답을 모두 복사해 주세요")
