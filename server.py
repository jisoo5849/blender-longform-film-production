# -*- coding: utf-8 -*-
"""BLOCKOUT 스튜디오의 웹 서버(파이썬 기본 기능만 쓴다).
  python server.py [포트]        → http://127.0.0.1:8770  이 컴퓨터에서만 열리는 문. 주인은 여기로 들어온다
함께 쓰기를 켜면 포트 +1 에 문을 하나 더 연다(share.py). 그 문으로 온 사람은 코드가 맞아야 들어오고, 이 컴퓨터의 폴더·설정·다운로드에는 닿지 못한다."""
import http.server
import io
import json
import mimetypes
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ai  # noqa: E402
import asks  # noqa: E402
import desk  # noqa: E402
import engine as E  # noqa: E402
import h3  # noqa: E402
import link  # noqa: E402
import local  # noqa: E402
import plans  # noqa: E402
import share  # noqa: E402
import window  # noqa: E402

PORT = int(next((a for a in sys.argv[1:] if a.isdigit()), 8770))
SETTINGS = os.path.join(E.WORKS, "settings.json")
STATIC = os.path.join(HERE, "static")
DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")
PICS, CLIPS, MOVES = (".png", ".jpg", ".jpeg", ".webp", ".bmp"), (".mp4", ".mov", ".webm", ".mkv", ".avi", ".gif"), (".fbx", ".bvh")
AI = {}                     # 도우미에게 맡긴 일: 번호 → {state, out, error}
DOOR = {"server": None}     # 함께 쓰기의 문


class Bad(Exception):
    """화면에 그대로 보여 줄 까닭"""


class Host(Bad):
    """이 컴퓨터의 주인만 할 수 있는 일"""


def settings(**k):
    s = E.read_json(SETTINGS, {})
    if k:
        s.update(k)
        E.write_text(SETTINGS, E.dump(s))
    return s


def inside(pid, rel):
    """작품 폴더 안의 파일만"""
    d = os.path.realpath(E.folder(pid))
    p = os.path.realpath(os.path.join(d, rel))
    if os.path.commonpath([d, p]) != d:
        raise Bad("작품 폴더 밖의 파일입니다")
    return p


def thumb(pid, rel):
    """영상에서 한 장면을 뽑아 작은 그림으로. 돌려줌: 그림의 자리"""
    out = "out/tmp/thumb_%s.jpg" % re.sub(r"\W+", "_", rel)
    p, src = inside(pid, out), inside(pid, rel)
    if not os.path.exists(p) or os.path.getmtime(p) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        for at in ("0.5", "0"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", at, "-i", src, "-vf", "scale=480:-2", "-frames:v", "1", p], **E.HIDE)
            if os.path.exists(p):
                break
    return out


def still(pid, rel, at=None):
    """도우미에게 보여 줄 그림. 영상이면 정한 초의 장면"""
    p = inside(pid, rel)
    if p.lower().endswith(PICS):
        return p
    if not p.lower().endswith(CLIPS):
        raise Bad("그림이나 영상만 읽을 수 있습니다")
    out = inside(pid, "out/tmp/ask.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at or 0.5), "-i", p, "-frames:v", "1", out], check=True, **E.HIDE)
    return out


def store(pid, name, src=None, data=None):
    """레퍼런스 파일을 작품의 refs/ 에 넣는다. 이름이 같고 내용이 다르면 번호를 붙인다"""
    base, ext = os.path.splitext(os.path.basename(name))
    ext = ext.lower()
    if ext not in PICS + CLIPS + MOVES:
        raise Bad("넣을 수 없는 파일입니다: %s (그림, 영상, fbx, bvh)" % ext)
    data = data if data is not None else open(src, "rb").read()
    if ext in PICS:
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception:                                           # noqa: BLE001  깨진 그림은 무엇이든 여기서 막는다
            raise Bad("그림으로 읽을 수 없는 파일입니다: %s. 다시 캡처하거나 png, jpg 로 저장해 넣어 주세요" % os.path.basename(name))
    base = re.sub(r"[^\w가-힣]+", "_", base).strip("_")[:60] or "ref"
    d = os.path.join(E.folder(pid), "refs")
    os.makedirs(d, exist_ok=True)
    for i in range(999):
        f = "%s%s%s" % (base, "_%d" % i if i else "", ext)
        p = os.path.join(d, f)
        if not os.path.exists(p):
            open(p, "wb").write(data)
            break
        if os.path.getsize(p) == len(data) and open(p, "rb").read() == data:
            break
    rel = "refs/" + f
    kind = "pic" if ext in PICS else "clip" if ext in CLIPS else "move"
    return {"file": rel, "name": os.path.basename(name), "kind": kind, "thumb": thumb(pid, rel) if kind == "clip" else rel if kind == "pic" else ""}


def server_state():
    """화면 위쪽의 서버 표시와 고를 수 있는 모델"""
    out = {"comfy": False, "queue": 0, "running": False, "models": [], "h3_ok": bool(settings().get("h3_ok")), "form": h3.FORM, "live": live(), "shelf": E.library()}
    link.connect()
    out["where"] = link.NOW["where"]
    try:
        q = E.comfy("/queue", timeout=5)
        out.update(comfy=True, queue=len(q.get("queue_pending", [])), running=bool(q.get("queue_running")))
        out["models"] = models()
        have = link.models() if link.NOW["llm"] else []
        out["llm"] = {k: next((m for m in ai.BIG[k] if m in have), "작은 모델") for k in ("글", "그림")}
    except (OSError, ValueError) as e:
        out["why"] = link.NOW["why"] or str(e)[:200]
        link.NOW["t"] = 0                                          # 자리를 옮겨 끊겼을 수 있으니 다음에 길을 다시 찾는다
        out["models"] = [{k: v for k, v in m.items() if k not in ("files", "draft", "final")} | {"ok": False, "lost": []} for m in local.every()]
    return out


def live(pid=""):
    """지금 웹앱에 비추는 Blender 창: 작업하는 실제 창이 먼저, 없으면 인형 배치를 보여 주는 창"""
    if desk.SEE["hwnd"] and pid in ("", desk.SEE["pid"]):
        s = desk.state()
        if s["on"]:
            return s
    return window.state() if pid in ("", window.W["pid"]) else {"on": False}


HAVE = {"t": 0, "at": "", "M": []}


def models():
    """고를 수 있는 로컬 모델과 서버에 없는 파일. 자주 바뀌지 않아 1분에 한 번만 본다"""
    if time.time() - HAVE["t"] > 60 or HAVE["at"] != link.NOW["comfy"]:
        HAVE.update(t=time.time(), at=link.NOW["comfy"], M=local.have(E.comfy))
    return HAVE["M"]


def job_list(pid):
    J = [j for j in E.Job.every.values() if j.pid == pid]
    return [j.view() for j in J if j.state == "run" or time.time() - (j.t1 or 0) < 3600][-12:]


def helper(fn):
    """도우미는 오래 걸릴 수 있어 뒤에서 돌리고 번호를 준다"""
    k = "a%d" % (len(AI) + 1)
    AI[k] = {"state": "run", "t": time.time()}

    def go():
        try:
            AI[k].update(state="done", out=fn())
        except subprocess.CalledProcessError:
            AI[k].update(state="error", error="파일을 읽지 못했습니다. 다른 파일로 다시 해 주세요")
        except Exception as e:                                      # noqa: BLE001
            AI[k].update(state="error", error=str(e) or type(e).__name__)
    threading.Thread(target=go, daemon=True).start()
    return {"ask": k}


def need_permit(model):
    """허가가 있어야 쓸 수 있는 모델인가"""
    m = next((m for m in local.every() if m["id"] == model), {})
    if m.get("permit") and not settings().get("h3_ok"):
        raise Bad("%s 는 라이선스가 한국을 제외합니다. MiniMax 의 사용 허가를 받은 뒤 '허가를 받았습니다'에 표시해야 만들 수 있습니다." % m["name"])


def yes(r):
    if not r["ok"]:
        raise Bad(r["why"])
    return r


# ── 부르는 것들 ── me = 부른 사람 {"host": 주인인가, "name": 이름, "role": edit | view}
OWNER = ("/api/settings", "/api/relay", "/api/share", "/api/model", "/api/claude")
OWNER_DO = ("bring", "open", "blender", "real")


def post(path, k, raw=None, me=None):
    me = me or {"host": True, "name": "", "role": "edit"}
    m = re.match(r"^/api/p/(\w+)/(\w+)$", path)
    by = " · " + me["name"] if me["name"] else ""
    if not me["host"]:
        if me["role"] == "view":
            raise Host("보기만 할 수 있는 링크로 들어왔습니다")
        if path in OWNER or m and m[2] in OWNER_DO:
            raise Host("스튜디오를 켜 둔 컴퓨터에서만 할 수 있는 일입니다")
    if path == "/api/projects":
        S = [min(3600, max(1, round(float(x)))) for x in (k.get("secs") or [4, 4, 4])[:400]]
        return {"id": E.create(str(k.get("title", ""))[:60], S, E.total_of(k.get("total")))}
    if path == "/api/relay":
        n = link.connect(force=True)
        if n["why"]:
            raise Bad(n["why"])
        return server_state()
    if path == "/api/settings":
        return settings(**{x: k[x] for x in ("h3_ok", "live", "name") if x in k})
    if path == "/api/share":
        return door(bool(k.get("on")), k.get("role", "edit"), bool(k.get("fresh")))
    if path == "/api/claude":                                       # 기준 이미지를 맡은 Claude 대화(studio.py listen · say · draw · give · sorry)
        return asks.act(k)
    if path == "/api/model":                                        # ComfyUI 에서 내보낸 워크플로우를 모델로 더하기
        try:
            g = json.loads(raw or b"")
        except ValueError:
            raise Bad("JSON 파일이 아닙니다")
        HAVE["t"] = 0
        return local.add(str(k.get("name", "내 모델"))[:40], g)
    if not m:
        raise Bad("없는 주소입니다")
    pid, do = m[1], m[2]
    d = E.folder(pid)
    if not os.path.exists(os.path.join(d, "graph.json")):
        raise Bad("없는 작품입니다")
    if do == "patch":
        return E.patch(pid, k)
    if do == "plan":                                                # 연출안을 노드에 넣기: Claude(studio.py) 또는 채팅에서 받아 붙여 넣은 것
        return {"notes": plans.apply(pid, k["plan"] if isinstance(k.get("plan"), dict) else plans.read(str(k.get("text", ""))), str(k.get("by") or "Claude")[:30] + by), "rev": E.touched(pid)}
    if do == "upload":
        return store(pid, k["name"], data=raw)
    if do == "bring":                                               # 다운로드 폴더에서 바로
        p = os.path.realpath(os.path.join(DOWNLOADS, k["name"]))
        if os.path.dirname(p) != os.path.realpath(DOWNLOADS):
            raise Bad("다운로드 폴더의 파일만 가져올 수 있습니다")
        i = store(pid, k["name"], src=p)
        if i["kind"] == "move" and not os.path.exists(os.path.join(E.SHELF, os.path.basename(k["name"]))):      # 다음 작품에서도 쓰게 동작 보관함에
            os.makedirs(E.SHELF, exist_ok=True)
            shutil.copyfile(p, os.path.join(E.SHELF, os.path.basename(k["name"])))
        return i
    if do == "shelf":                                               # 동작 보관함에서
        if k.get("name") not in E.library():
            raise Bad("동작 보관함에 없는 동작입니다")
        rel = plans.bring(d, k["name"])
        return {"file": rel, "name": k["name"] + ".fbx", "kind": "move", "thumb": ""}
    if do == "real":                                                # 실제 Blender 파일
        return real(pid, k)
    if do == "approve":
        return yes(E.approve(pid, k["what"], k.get("on", []), (k.get("said") or "승인 (웹앱에서 누름)") + by))
    if do == "look":
        return yes(E.bridge(pid, "look", sid=k["sid"], file=inside(pid, k["file"]), own=bool(k.get("own")), said=(k.get("said") or "이 그림을 기준으로 (웹앱에서 고름)") + by))
    if do == "face":
        inside(pid, k["file"])
        return yes(E.choose_face(pid, k["who"], k["file"], bool(k.get("own")), (k.get("said") or "이 얼굴로 (웹앱에서 고름)") + by))
    if do == "run":
        return run(pid, k, by, me["host"])
    if do == "choose":
        return E.choose_clip(pid, k["sid"], k["file"])
    if do == "photo":
        return yes(E.choose_photo(pid, k["sid"], k["key"], k["file"]))
    if do == "review":
        return yes(E.bridge(pid, "record", **{x: str(k.get(x, "")).strip() for x in ("direction", "motion", "detail", "place", "mood", "next")}, **({"by": me["name"]} if me["name"] else {})))
    if do == "cancel":
        j = E.Job.every.get(k.get("job"))
        if j and j.pid == pid:
            j.cancel()
        return {}
    if do == "ai":
        return think(pid, k)
    if do == "blender":                                             # 진짜 Blender 창
        if k.get("do") == "show":
            desk.hide()
            return window.show(pid, str(k.get("sid", "")))
        return window.close() if k.get("do") == "close" else window.do(k)
    if do == "open" and link.BOX:
        raise Bad("Docker 안에서는 창을 열 수 없습니다. 꾸러미의 app/작품/%s 폴더를 직접 여세요%s" % (pid, ". Blender 파일은 그 안의 out/scene.blend 입니다" if k.get("what") == "blender" else ""))
    if do == "open":                                                # 폴더 · Blender 파일
        if k.get("what") == "blender":
            blend = os.path.join(d, "out", "scene.blend")
            exe = E.bridge(pid, "blender").get("exe")
            if not exe or not os.path.exists(blend):
                raise Bad("먼저 BLOCKOUT 을 만들어 주세요")
            copy_ = os.path.join(d, "out", "보기용.blend")              # 웹앱이 다시 지을 때 부딪히지 않게 사본을 연다
            shutil.copyfile(blend, copy_)
            subprocess.Popen([exe, copy_], creationflags=0x00000008 if os.name == "nt" else 0)
        elif os.name == "nt":
            os.startfile(d)                                         # noqa: S606
        return {}
    raise Bad("없는 일입니다: " + do)


def real(pid, k):
    """BLOCKOUT 을 실제 Blender 파일로: 잇기 · 창 비추기 · 다시 가져오기. 이 컴퓨터의 주인만"""
    do, sid = k.get("do"), str(k.get("sid", ""))
    x = E.real_of(pid, E.load(pid), sid, True) if sid else None
    if do == "pick":
        return {"file": desk.pick(os.path.dirname(x["src"]) if x else os.path.dirname(HERE))}
    if do == "link":
        f = str(k.get("file", "")).strip().strip('"')
        if not f:
            raise Bad("어느 Blender 파일인지 골라 주세요")
        return {"job": E.link_real(pid, sid, f).id, "live": desk.show(pid, sid, f)}
    if do in ("hide", "play", "stop", "at", "look"):
        return desk.hide() if do == "hide" else desk.show(pid, sid) if do == "look" else desk.do(do, k.get("u", 0))      # look = 아직 잇지 않은 화면에서, 켜져 있는 창을 비춰 보기
    if do == "who":
        return {"job": E.pair_real(pid, sid, k.get("who") or {}).id}
    if do in ("split", "whole"):                                   # 컷이 여럿인 파일: 화면으로 나누기 · 통째로 한 화면
        return {"job": (E.split_real if do == "split" else E.whole_real)(pid, sid).id}
    if do == "drop":
        desk.hide()
        return E.drop_real(pid, sid)
    if not x:
        raise Bad("이 화면에는 이은 Blender 파일이 없습니다")
    if do == "show":
        return desk.show(pid, sid, x["src"])
    if do == "open":                                                # 실제 Blender 로 열거나, 열려 있으면 앞으로
        desk.open_file(x["src"])
        return desk.show(pid, sid, x["src"])
    if do == "again":
        return {"job": E.make_real(pid, [sid]).id}
    if do == "now":                                                 # 저장 안 한 것까지 지금 모습 그대로
        return {"job": E.make_real(pid, [sid], desk.save_copy(x["src"], os.path.join(E.folder(pid), "out", "tmp", "now_%s.blend" % sid))).id}
    if do == "folder":
        subprocess.Popen(["explorer", "/select,", x["src"]]) if os.name == "nt" else None
        return {}
    raise Bad("없는 일입니다")


def run(pid, k, by, host=True):
    """만들기 단추들"""
    what, sid, q = k["what"], k.get("sid", ""), "final" if k.get("quality") == "final" else "draft"
    if what == "look":                                              # 기다리는 Claude 대화가 있으면 거기에 맡긴다. 이 컴퓨터의 주인이 누른 것만: 한 사람의 Claude 로 다른 사람의 부탁을 대신 처리하지 않는다
        if host and not k.get("quick") and asks.alive():
            return {"job": asks.make_look(pid, sid).id, "claude": True}
        return {"job": E.make_look(pid, sid, min(6, int(k.get("n", 2)))).id}
    if what == "face":
        yes(E.approve(pid, ["gpu"], [s["id"] for s in E.plan_of(E.load(pid))["shots"] if k["who"] in s["who"]] or [], "얼굴 만들기를 누름 (웹앱)" + by))
        return {"job": E.make_face(pid, k["who"], min(6, int(k.get("n", 3)))).id}
    if what == "block":
        return {"job": E.make_block(pid, sid).id}
    if what in ("photo", "video"):
        S, M = k.get("sids") or [sid], k.get("models") or {}
        for s in S if what == "video" else []:
            need_permit(M.get(s) or k.get("model", "vace"))
        yes(E.approve(pid, ["gpu"], S, "실사 만들기를 누름 (웹앱)" + by))      # 이 단추를 누른 것이 GPU 를 써도 된다는 말이고, 진행은 이 화면에 보인다
        yes(E.approve(pid, ["submit"], [], "실사 만들기를 누름 (웹앱)" + by))
        J = E.make_many(pid, what, S, q, lambda s: M.get(s) or k.get("model", "vace"))
        return {"job": J[0], "jobs": J}
    if what == "join":
        return {"job": E.make_film(pid).id}
    raise Bad("없는 일입니다: " + what)


def think(pid, k):
    """AI 도우미에게 맡기기"""
    g = E.load(pid)
    if k["what"] == "plan":
        p = E.plan_of(g)
        story = "\n".join(n["data"].get("text", "") for n in E.by_type(g, "scenario")).strip()
        if not story:
            raise Bad("시나리오를 먼저 써 주세요")

        def write():
            x = ai.plan(story, [s["sec"] for s in p["shots"]], E.people_of(g), p.get("look"), str(k.get("note", ""))[:600])
            return {"notes": plans.apply(pid, x, x.pop("model", "") or "AI"), "rev": E.touched(pid)}
        return helper(write)
    if k["what"] == "say":                                          # 레퍼런스 노드에 우리말로 적은 부탁
        return helper(lambda: ai.say(k["kind"], str(k["text"])[:1200]))
    if k["what"] == "move":                                         # 동작 파일을 대역으로 그려 보기
        inside(pid, k["file"])
        return helper(lambda: E.motion_look(pid, k["file"], k.get("at")))
    return helper(lambda: ai.read(k["what"], still(pid, k["file"], k.get("at"))))


def get(path, q, me=None):
    me = me or {"host": True, "name": "", "role": "edit"}
    if path == "/api/me":
        return {**me, "name": me["name"] or settings().get("name", ""), "live": settings().get("live", True), **({"share": share.state()} if me["host"] else {})}
    if path == "/api/projects":
        return {"projects": E.works()}
    if path == "/api/server":
        return server_state()
    if path == "/api/blender":                                      # 켜져 있는 Blender 창과 최근 파일
        if not me["host"]:
            raise Host("스튜디오를 켜 둔 컴퓨터에서만 볼 수 있습니다")
        return {"open": [{x: w[x] for x in ("file", "name", "dirty", "min")} for w in desk.every()], "recent": desk.recent([os.path.dirname(HERE)], [E.WORKS]) if "recent" in q else [], "can": desk.WIN}
    if path == "/api/share" and me["host"]:
        return dict(share.state(), **({"blocked": share.blocked()} if "wall" in q and share.ON["on"] else {}))
    if path == "/api/downloads":                                    # 방금 받은 동작 파일이 위로
        if not me["host"]:
            raise Host("스튜디오를 켜 둔 컴퓨터에서만 볼 수 있습니다")
        F = [f for f in os.listdir(DOWNLOADS) if f.lower().endswith(MOVES)] if os.path.isdir(DOWNLOADS) else []
        F.sort(key=lambda f: -os.path.getmtime(os.path.join(DOWNLOADS, f)))
        return {"files": [{"name": f, "ago": round(time.time() - os.path.getmtime(os.path.join(DOWNLOADS, f)))} for f in F[:20]]}
    m = re.match(r"^/api/ai/(a\d+)$", path)
    if m:
        return AI.get(m[1], {"state": "error", "error": "없는 번호입니다"})
    m = re.match(r"^/api/p/(\w+)(?:/(\w+))?$", path)
    if m:
        pid, do = m[1], m[2]
        g = E.load(pid)
        if g is None:
            raise Bad("없는 작품입니다")
        if not do:
            E.unpack(E.folder(pid), cards=False)
            return {"graph": g, "status": E.status(pid), "results": E.results(pid), "jobs": job_list(pid)}
        if do == "graph":
            return {"graph": g}
        if do == "live":                                            # 가볍게: 도는 일, 그래프가 몇 번째로 고쳐졌는지, 새로 짓거나 만든 때
            E.follow_real(pid)                                      # 이은 Blender 파일을 저장했으면 결과를 다시 가져온다
            return {"jobs": job_list(pid), "rev": E.touched(pid), "claude": me["host"] and asks.alive(), "blender": live(pid)}
        if do == "status":
            return {"status": E.status(pid), "results": E.results(pid), "jobs": job_list(pid)}
        if do == "history":
            return E.bridge(pid, "history")
        if do == "claude":                                          # Claude 에게 부탁할 말
            me_ = "Docker 꾸러미(blockout-studio-docker)의 app/CLAUDE.md" if link.BOX else os.path.join(HERE, "CLAUDE.md")
            return {"look": "%s 를 읽고, BLOCKOUT 스튜디오의 기준 이미지 단추를 받아 줘. 내가 그만하라고 할 때까지 이어서." % me_, "chat": plans.request(pid), "code": "%s 를 읽고, BLOCKOUT 스튜디오 작품 %s(%s)의 연출안을 짜서 노드에 넣어 줘. 승인은 내가 웹앱에서 할게." % (me_, pid, g.get("title", "")),
                    "block": "%s 를 읽고, BLOCKOUT 스튜디오 작품 %s(%s)의 %s 화면을 실제 Blender 에서 만들어 이 노드에 이어 줘. 승인은 내가 웹앱에서 할게." % (me_, pid, g.get("title", ""), re.sub(r"\W", "", q.get("sid", "")) or "모든")}
        if do == "now":                                             # 지금 노드에 들어 있는 연출안(studio.py get)
            return {**plans.current(pid), "status": E.status(pid)["shots"], "jobs": job_list(pid)}
    raise Bad("없는 주소입니다")


def door(on, role="edit", fresh=False):
    """함께 쓰기의 문을 열고 닫는다. 켰는지와 링크의 코드를 이 컴퓨터의 설정에 적어 두어, 웹앱을 다시 켜도 같은 링크로 이어진다. fresh = 새 링크로 바꾼다"""
    if on and link.BOX and not share.TOLD:
        raise Bad("Docker 안에서는 이 컴퓨터의 주소를 알 수 없습니다. 꾸러미의 .env 파일에서 SHARE_IP 에 이 컴퓨터의 주소(예: 192.168.0.50)를 적고 다시 켜 주세요")
    if on and DOOR["server"] is None:
        w = type("Outside", (Web,), {"outside": True})
        try:
            DOOR["server"] = Server((os.environ.get("BLOCKOUT_DOOR", "0.0.0.0"), PORT + 1), w)      # 자동 시험은 이 컴퓨터 안에서만 연다(Windows 방화벽이 묻는 창이 뜨지 않게)
        except OSError:
            raise Bad("%d 번 포트를 다른 프로그램이 쓰고 있어 열지 못했습니다" % (PORT + 1))
        threading.Thread(target=DOOR["server"].serve_forever, daemon=True).start()
    if not on and DOOR["server"] is not None:
        DOOR["server"].shutdown()
        DOOR["server"].server_close()
        DOOR["server"] = None
    was = settings().get("share") or {}
    out = share.turn(on, PORT + 1, role, was.get("code", ""), fresh)
    settings(share={"on": on, "role": share.ON["role"], "code": share.ON["code"] or was.get("code", "")})
    return out


def resume():
    """함께 쓰기를 켜 둔 채로 웹앱을 껐다 켰으면 같은 링크로 이어서 켠다. 돌려줌: 알릴 말"""
    was = settings().get("share") or {}
    if not was.get("on"):
        return ""
    try:
        door(True, was.get("role", "edit"))
        return "함께 쓰기를 이어서 켰습니다. 링크는 전과 같습니다."
    except Bad as e:
        return "함께 쓰기를 켜지 못했습니다: %s" % e


class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    outside = False                                                 # 함께 쓰기의 문으로 온 것인가

    def log_message(self, *a):
        pass

    def who(self):
        """부른 사람. 받지 않을 것이면 None, 아직 들어오지 않은 사람이면 빈 묶음"""
        name = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if self.command not in ("GET", "HEAD") and self.headers.get("X-Blockout") != "1":      # 다른 웹 페이지가 몰래 부르지 못하게
            return None
        if not self.outside:
            return {"host": True, "name": settings().get("name", ""), "role": "edit"} if name in ("127.0.0.1", "localhost") else None
        if not share.allowed(self.client_address[0]) or name not in [ip for _, ip in share.places()] + ["127.0.0.1", "localhost"]:
            return None
        g = share.guest(self.headers.get("Cookie"))
        return {"host": False, "name": g["name"], "role": g["role"]} if g else {}

    def send(self, code, body, kind="application/json; charset=utf-8", **head):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def answer(self, fn, *a):
        try:
            out, code = fn(*a), 200
        except Host as e:
            out, code = {"error": str(e)}, 403
        except Bad as e:
            out, code = {"error": str(e)}, 400
        except (ValueError, KeyError, RuntimeError) as e:
            out, code = {"error": str(e) or type(e).__name__}, 400
        except subprocess.CalledProcessError:
            out, code = {"error": "파일을 읽지 못했습니다. 다른 파일로 다시 해 주세요"}, 400
        except OSError as e:
            out, code = {"error": "닿지 않거나 읽을 수 없습니다: %s" % e}, 502
        except Exception as e:                                      # noqa: BLE001
            out, code = {"error": "%s: %s" % (type(e).__name__, e)}, 500
        self.send(code, json.dumps(out, ensure_ascii=False).encode())

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        path, q = urllib.parse.unquote(u.path), dict(urllib.parse.parse_qsl(u.query))
        me = self.who()
        if me is None:
            return self.send(403, b"{}")
        if path == "/ping":                                         # 들어가는 파일이 닿는 주소를 찾을 때
            return self.send(200, b"BLOCKOUT", "text/plain")
        if not me:                                                  # 아직 들어오지 않은 사람에게는 들어오는 화면만
            return self.send(401, b'{"error": "join"}') if path.startswith(("/api/", "/f/", "/window/")) else self.file(os.path.join(STATIC, "join.html"))
        if path.startswith("/api/"):
            if path == "/api/share/ticket" and me["host"]:
                if not share.ON["on"]:
                    return self.send(400, json.dumps({"error": "먼저 함께 쓰기를 켜 주세요"}, ensure_ascii=False).encode())
                return self.send(200, share.ticket().encode(), "text/html; charset=utf-8", Content_Disposition="attachment; filename*=UTF-8''" + urllib.parse.quote("BLOCKOUT 스튜디오 들어가기.html"))
            return self.answer(get, path, q, me)
        if path == "/window/view":                                  # 진짜 Blender 창의 화면
            try:
                b, n = desk.view(int(q.get("after") or -1), min(1920, max(320, int(q.get("w") or 1280))), "only" in q) if desk.SEE["hwnd"] else window.view(int(q.get("after") or -1))
                return self.send(200, b, "image/jpeg", X_N=n)
            except (ValueError, OSError) as e:
                return self.send(404, str(e).encode(), "text/plain; charset=utf-8")
        m = re.match(r"^/f/(\w+)/(.+)$", path)
        try:
            if m:
                if not me["host"] and not m[2].lower().endswith(PICS + CLIPS):      # 밖에는 그림과 영상만. 원본 동작 파일과 코드는 나가지 않는다
                    return self.send(403, "그림과 영상만 받을 수 있습니다".encode(), "text/plain; charset=utf-8")
                p = inside(m[1], thumb(m[1], m[2]) if "thumb" in q else m[2])
            else:
                p = os.path.realpath(os.path.join(STATIC, path.lstrip("/") or "index.html"))
                if os.path.commonpath([os.path.realpath(STATIC), p]) != os.path.realpath(STATIC):
                    return self.send(403, b"{}")
            self.file(p)
        except (Bad, ValueError, OSError):
            self.send(404, "없는 파일입니다".encode(), "text/plain; charset=utf-8")

    do_HEAD = do_GET

    def file(self, p):
        """파일 보내기. 영상을 앞뒤로 넘길 수 있게 일부만 달라는 부탁도 받는다"""
        kind = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8"}.get(os.path.splitext(p)[1], mimetypes.guess_type(p)[0] or "application/octet-stream")
        n, r = os.path.getsize(p), re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
        if not r or not n:
            return self.send(200, open(p, "rb").read(), kind, Accept_Ranges="bytes")
        a = int(r[1]) if r[1] else max(0, n - int(r[2] or 0))
        b = min(n - 1, int(r[2])) if r[1] and r[2] else n - 1
        if a > b:
            return self.send(416, b"", kind, Content_Range="bytes */%d" % n)
        with open(p, "rb") as f:
            f.seek(a)
            self.send(206, f.read(b - a + 1), kind, Accept_Ranges="bytes", Content_Range="bytes %d-%d/%d" % (a, b, n))

    def do_POST(self):
        n, me = int(self.headers.get("Content-Length") or 0), self.who()
        u = urllib.parse.urlsplit(self.path)
        most = (800 if me and me.get("host") else 300 if me else 0.01) * 2 ** 20
        if me is None or n > most or not me and u.path != "/api/join":
            self.close_connection = True
            if n < 2 ** 20:                                         # 읽지 않고 끊으면 부른 쪽이 답 대신 끊김 오류를 받는다
                self.rfile.read(n)
            return self.send(403 if me is None or me else 401, b"{}")
        body = self.rfile.read(n)
        if u.path.endswith("/upload") or u.path == "/api/model":
            return self.answer(post, u.path, dict(urllib.parse.parse_qsl(u.query)), body, me)
        try:
            k = json.loads(body or b"{}")
        except ValueError:
            return self.send(400, json.dumps({"error": "읽을 수 없는 부탁입니다"}).encode())
        if u.path == "/api/join" and self.outside:
            try:
                t = share.join(k.get("code"), k.get("name"), self.client_address[0])
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}, ensure_ascii=False).encode())
            return self.send(200, b"{}", Set_Cookie="blockout=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400" % t)
        self.answer(post, u.path, k, None, me)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"                           # Windows 에서는 켜면 두 개가 같은 포트에 붙는다


def main():
    os.makedirs(E.WORKS, exist_ok=True)
    url = "http://127.0.0.1:%d/" % PORT
    try:
        s = Server((os.environ.get("BLOCKOUT_HOST", "127.0.0.1"), PORT), Web)      # Docker 안에서만 0.0.0.0. 그때도 compose.yaml 이 이 컴퓨터(127.0.0.1)에서만 닿게 한다
    except OSError:
        print("이미 켜져 있습니다 → " + url)
        if "--no-open" not in sys.argv:
            webbrowser.open(url)
        return
    print("BLOCKOUT 스튜디오 → %s\n이 창을 닫으면 꺼집니다." % url, flush=True)
    threading.Thread(target=lambda: print(link.connect()["why"] or "GPU 서버에 이어졌습니다(%s)" % link.NOW["comfy"], flush=True), daemon=True).start()
    said = resume()
    if said:
        print(said, flush=True)
    if "--no-open" not in sys.argv:
        threading.Timer(0.6, webbrowser.open, (url,)).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        window.close()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
