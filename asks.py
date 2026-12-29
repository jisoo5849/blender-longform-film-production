# -*- coding: utf-8 -*-
"""'기준 이미지 만들기'를 Claude 에게 맡기는 길.
웹앱 안에는 Claude 가 없다. 이 컴퓨터에 켜 둔 Claude Code 대화가 `python studio.py listen` 으로 기다리고 있으면, 단추를 누른 것이 그 대화로 간다.
  전하기(listen) → Claude 가 레퍼런스를 보고 글을 써서 그리게 함(draw) → 나온 그림을 보고 틀렸으면 다시(draw) → 고를 그림만 노드에(give)
그림은 전과 같이 GPU 서버 의 Qwen-Image 가 그린다. 고르는 것(승인)은 사용자가 하고, 여기에는 승인하는 길이 없다.
기다리는 대화가 없거나 함께 쓰기로 들어온 사람이 누르면 engine.make_look 이 정해진 틀로 바로 두 장을 그린다."""
import json
import os
import queue
import re
import subprocess
import threading
import time

import engine as E
import plans

HEARD, REST = 6, 45                                                 # 기다리는 대화의 소식이 이만큼(초) 끊기면 없는 것으로 본다 · 하나를 마치고 다시 기다리기까지 봐주는 초
FIRST, NEXT = 300, 900                                              # 전한 뒤 대화가 깨어나기까지, 깨어나 일하는 동안 말이 없어도 기다리는 초
NOW = {"heard": 0.0, "sign": 0.0}                                   # 마지막으로 기다리고 있던 때 · 마지막으로 일하고 있던 때
ASKS, LOCK = {}, threading.Lock()                                   # 작업 번호 → 맡긴 일
STEPS = [("Claude 에게 전하기", "몇 초"), ("레퍼런스를 보고 그릴 글 쓰기", "1~2분"), ("그리기", "20~60초"), ("그림 살펴보기", "틀린 곳이 있으면 다시 그립니다")]
PICS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


class Ask:
    def __init__(self, j):
        self.j, self.took, self.box, self.n, self.reply = j, 0.0, queue.Queue(), 0, {}


def busy():
    return any(a.took for a in list(ASKS.values()))


def alive():
    """맡길 수 있는 Claude 대화가 있는가"""
    t = time.time()
    return t - NOW["heard"] < HEARD or t - NOW["sign"] < REST or busy()


# ── 웹앱 쪽 ──
def make_look(pid, sid):
    """단추를 누른 것. 작업 하나로 돌아서 노드에 어디까지 왔는지 보이고, 멈추기도 된다"""
    def fn(j):
        j.step(0)
        r = E.bridge(pid, "ready", sid=sid)
        if not r["ok"]:
            raise RuntimeError(r["why"])
        a = ASKS[j.id] = Ask(j)
        try:
            while True:
                m = wait(a)
                if m["do"] == "give":
                    for f, say in m["files"]:
                        E.add_result(pid, sid=sid, kind="look", file=f, by="Claude", say=say)
                    return
                if m["do"] == "sorry":
                    raise RuntimeError(m["why"])
                draw(a, m)
        finally:
            ASKS.pop(j.id, None)
    return E.start(pid, "look", sid, "%s 기준 이미지" % sid, STEPS, fn)


def wait(a):
    """Claude 의 다음 부탁이 올 때까지. 대화가 닫혔거나 너무 오래 답이 없으면 까닭을 말하고 그만둔다"""
    while True:
        if a.j.dead:
            raise E.Stop()
        try:
            return a.box.get(timeout=0.4)
        except queue.Empty:
            t = time.time()
        if not a.took:
            a.j.now = "앞에 맡긴 그림을 마치면 시작합니다" if busy() else ""
            if not alive() and t - a.j.t0 > HEARD:
                raise RuntimeError("기다리던 Claude 대화가 닫혔습니다. 다시 누르면 Claude 없이 바로 두 장을 그립니다.")
        else:
            most = NEXT if NOW["sign"] > a.took else FIRST          # 여러 화면을 함께 맡겼으면, 앞의 화면을 그리는 것도 일하는 것이다
            if t - max(a.took, NOW["sign"]) > most:
                raise RuntimeError("Claude 가 %d분 넘게 답하지 않습니다. 대화 창에 멈춘 것이 있는지 봐 주세요. 다시 누르면 Claude 없이 바로 두 장을 그립니다." % (most // 60))


def draw(a, m):
    """Claude 가 쓴 글대로 그린다. 잘못되면 작업을 끝내지 않고 까닭을 돌려줘서 고쳐 부르게 한다"""
    j = a.j
    j.step(2, "%d장" % len(m["items"]))
    try:
        r = E.bridge(j.pid, "draw", sid=j.sid, items=m["items"], seed=int(time.time()) % 90000 + 1)
        if not r["ok"]:
            raise RuntimeError(r["why"])
        files = ["out/raw/" + f for f in j.gpu("look_" + j.sid)]
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as e:
        if j.dead:
            raise E.Stop()
        a.reply = {"n": m["n"], "state": "error", "error": str(e)[-1500:]}
        j.step(1, "그리지 못해 다시 준비하는 중")
    else:
        files.sort(key=lambda f: int(re.search(r"_c(\d+)_", f)[1]))
        a.reply = {"n": m["n"], "state": "done", "works": E.WORKS.replace("\\", "/"), "files": [os.path.join(E.folder(j.pid), f).replace("\\", "/") for f in files]}
        j.step(3)
    NOW["sign"] = time.time()


# ── Claude 쪽(studio.py 가 부른다) ──
def act(k):
    do = k.get("do")
    if do == "listen":
        return listen()
    a = ASKS.get(str(k.get("job")))
    if a is None or a.j.dead:
        raise ValueError("이미 끝났거나 사용자가 멈춘 부탁입니다: %s" % k.get("job"))
    NOW["sign"] = time.time()
    if do == "say":
        a.j.now = str(k.get("text", ""))[:80]
        return {}
    if do == "reply":
        return a.reply if a.reply.get("n") == k.get("n") else {"state": "run"}
    d = E.folder(a.j.pid)
    if do == "draw":
        m = {"items": [item(d, q) for q in k["items"][:4]]}
        if not m["items"]:
            raise ValueError("그릴 것이 없습니다")
    elif do == "give":
        m = {"files": [(inside(d, f), str(say or "")[:200]) for f, say in k["files"][:4]]}
        if not m["files"]:
            raise ValueError("넣을 그림이 없습니다")
    elif do == "sorry":
        m = {"why": "Claude: " + str(k.get("why") or "그리지 못했습니다")[:600]}
    else:
        raise ValueError("없는 일입니다: %s" % do)
    a.n += 1
    a.box.put(dict(m, do=do, n=a.n))
    return {"n": a.n}


def listen():
    """기다리는 대화가 1초마다 부른다 → 새로 맡긴 일들. 받아 가면 studio.py 가 끝나면서 그 대화가 깨어난다"""
    out = []
    with LOCK:
        NOW["heard"] = time.time()
        for a in [a for a in list(ASKS.values()) if not a.took]:
            try:
                text = brief(a.j.pid, a.j.sid)
            except Exception as e:                                  # noqa: BLE001  읽을 수 없는 작품이면 노드에 까닭을 보인다
                a.box.put({"do": "sorry", "why": "맡길 것을 정리하지 못했습니다: %s" % e})
                continue
            a.took = time.time()
            a.j.step(1, "Claude 에게 전했습니다")
            out.append({"job": a.j.id, "text": text})
    return {"asks": out, "works": E.WORKS.replace("\\", "/")}


def inside(d, f):
    """작품 폴더 안의 그림만 → 작품 폴더에서 본 자리"""
    f = str(f).replace("\\", "/").rsplit("/%s/" % os.path.basename(d), 1)[-1]      # 웹앱이 Docker 안에 있으면 Claude 는 바깥의 자리로 적는다. 작품 폴더 아래만 남긴다
    d, p = os.path.realpath(d), os.path.realpath(os.path.join(d, f))
    if os.path.commonpath([d, p]) != d or not p.lower().endswith(PICS) or not os.path.isfile(p):
        raise ValueError("작품 폴더 안에 없는 그림입니다: %s" % f)
    return os.path.relpath(p, d).replace("\\", "/")


def item(d, q):
    """그릴 것 하나: prompt(영어) · pics 본보기 그림(세 장까지)과 sizes(백만 화소) · fix 고칠 그림 · steps"""
    text = str(q.get("prompt") or "").strip()
    pics, fix = [inside(d, f) for f in q.get("pics") or []], inside(d, q["fix"]) if q.get("fix") else ""
    if not text:
        raise ValueError("prompt 가 비어 있습니다")
    if len(pics) + bool(fix) > 3:
        raise ValueError("그림은 고칠 그림까지 모두 세 장까지 넣을 수 있습니다")
    sizes = [min(1.2, max(0.05, float(x))) for x in q.get("sizes") or []][:len(pics)]
    return {"prompt": text[:4000], "pics": pics, "fix": fix, "sizes": sizes + [0.6] * (len(pics) - len(sizes)), "steps": min(40, max(4, int(q.get("steps") or 8)))}


# ── 무엇을 그릴지 ──
def still(d, i):
    """영상 레퍼런스에서 볼 순간의 장면"""
    out = "out/tmp/%s_%s.png" % (re.sub(r"\W+", "_", os.path.splitext(i["file"])[0]), str(i.get("at") or 0.5).replace(".", "_"))
    if not os.path.exists(os.path.join(d, out)):
        os.makedirs(os.path.join(d, "out", "tmp"), exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(i.get("at") or 0.5), "-i", os.path.join(d, i["file"]), "-frames:v", "1", os.path.join(d, out)], **E.HIDE)
    return out


def brief(pid, sid):
    """그릴 글을 쓰는 데 필요한 것을 모두 글로. 그림은 열어 볼 수 있게 파일의 자리를 적는다"""
    g, x, d = E.load(pid), plans.current(pid), E.folder(pid)
    P, k = {p["id"]: p for p in x["people"]}, next(i for i, s in enumerate(x["shots"]) if s["id"] == sid)
    s, L = x["shots"][k], []
    at = lambda f: os.path.join(d, f).replace("\\", "/")  # noqa: E731
    look = lambda i: "out/look/%s-look.png" % i  # noqa: E731
    L += ["%s (%s) · %s · %g초 · 화면 %d개 가운데 %d번째 · %s · %s" % (x["title"], pid, sid, s["sec"], len(x["shots"]), k + 1, x["ratio"], E.LOOKS.get(x["look"], E.LOOKS["real"])[0]), "작품 폴더: " + d.replace("\\", "/"), "", "이야기:", x["story"] or "(비어 있음)", ""]
    ko = {"see": "보이는 것", "know": "알게 되는 것", "feel": "느낌", "why": "왜 이 구도인가", "act": "일어나는 일", "pose": "자세와 표정", "place": "장소", "light": "빛"}
    L += ["%s: %s" % (n, s[w]) for w, n in ko.items() if s.get(w)]
    L.append("카메라(side: 첫 사람의 정면 0, 그 사람의 왼쪽 90, 오른쪽 -90, 뒤 180): " + json.dumps(s["camera"], ensure_ascii=False))
    L.append("사람 자리(m, yaw 0 = 보는 사람 쪽을 봄, 90 = 오른쪽을 봄): " + json.dumps([{q: p[q] for q in ("who", "x", "y", "yaw", "do", "lookat") if q in p} for p in s["people"]], ensure_ascii=False) if s["people"] else "이 화면에는 사람이 없습니다")
    if s["things"]:
        L.append("물건: " + ", ".join("%s(x %g, y %g)" % (t["kind"], t.get("x", 0), t.get("y", 0)) for t in s["things"]))
    for w in s.get("who", []):
        p = P.get(w)
        if p:
            f = "out/ref/%s-front.png" % w
            L.append("인물 %s: %s (%s, %d cm). %s · 얼굴 그림: %s" % (w, p.get("name", ""), p.get("word", ""), round(float(p.get("height") or 1.7) * 100), p.get("look", ""), at(f) if os.path.exists(os.path.join(d, f)) else "정하지 않음"))
    L += ["", "레퍼런스 (따옴표 안은 사용자가 쓴 우리말, 영어는 내장 AI 가 옮겼거나 사용자가 적은 것):"]
    for kind, nodes in E.refs_for(g, sid).items():
        rows = []
        for q in (n["data"] for n in nodes):
            rows += ['"%s"' % q["say"].strip()] if (q.get("say") or "").strip() else []
            rows += ["영어 " + v.strip() for v in (q.get("text"), q.get("light")) if (v or "").strip()]
            for i in q.get("items", []):
                f = i.get("file", "")
                rows.append("주소 %s (열 수 없음)" % i["link"] if i.get("link") else "그림 " + at(f) if i.get("kind") == "pic" else "영상 %s · 볼 순간 %s" % (at(f), at(still(d, i))) if i.get("kind") == "clip"
                            else "동작 파일 %s%s" % (i.get("name", f), " · 그 자세 %s (회색 대역)" % at(i["pic"]) if i.get("pic") else ""))
            if not rows and q.get("ai"):
                rows.append("연출안대로")
        L.append("- %s: %s" % (E.KO[kind], " / ".join(rows) or ("없이 하기로 함" if kind in (g.get("skip") or {}).get(sid, []) else "비어 있음")))
    others = ["%s %s%s" % (q["id"], q.get("see") or "(아직 안 적음)", " · 정한 그림 " + at(look(q["id"])) if os.path.exists(os.path.join(d, look(q["id"]))) else "") for q in x["shots"] if q["id"] != sid]
    L += ["", "다른 화면:"] + ["- " + q for q in others] if others else []
    was = [r for r in E.results(pid) if r["kind"] == "look" and r["sid"] == sid and os.path.exists(os.path.join(d, r["file"]))][-4:]
    if was:
        L += ["", "앞서 그린 후보(다시 누르셨으니 이것과 다르게):"] + ["- %s%s" % (at(r["file"]), " · " + r["say"] if r.get("say") else "") for r in was]
    if os.path.exists(os.path.join(d, look(sid))):
        L.append("지금 정한 그림: " + at(look(sid)))
    say = ((E.node_for(g, "look", sid) or {}).get("data", {}).get("say") or "").strip()
    if say:
        L += ["", '사용자가 이번에 부탁한 말: "%s"' % say]
    return "\n".join(L + ["", "화풍(그릴 글 끝에 저절로 붙음): " + (E.plan_of(g).get("style") or E.LOOKS.get(x["look"], E.LOOKS["real"])[1])])
