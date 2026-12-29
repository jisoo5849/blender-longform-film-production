# -*- coding: utf-8 -*-
"""웹앱의 시험. Blender·ComfyUI·GPU 를 쓰지 않는다(ffmpeg 필요, 약 20초).   python tests/test_app.py
작품 만들기 → 작업 폴더로 바꾸기 → 레퍼런스 넣기 → 승인 차례 → 화면마다 따로 지은 표시 → 연출안 넣기 → 여럿이 함께 고치기 → 로컬 모델 → 함께 쓰기의 문 → 밖에서 부르지 못하게 막기."""
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="웹앱 시험 ")                              # 한글과 빈칸이 있는 자리에서도 되는지 함께 본다
os.environ.update(BLOCKOUT_WORKS=os.path.join(TMP, "작품"), COMFYUI_URL="http://127.0.0.1:9", BLOCKOUT_LLM="", BLOCKOUT_DOOR="127.0.0.1")      # 서버에는 닿지 않는다
sys.path.insert(0, APP)
sys.argv = ["server.py", "8791"]
import ai  # noqa: E402
import desk  # noqa: E402
import engine as E  # noqa: E402
import h3  # noqa: E402
import local  # noqa: E402
import plans  # noqa: E402
import server as S  # noqa: E402
import share  # noqa: E402
from PIL import Image  # noqa: E402


def png(tone=(90, 90, 90)):
    b = io.BytesIO()
    Image.new("RGB", (640, 360), tone).save(b, "PNG")
    return b.getvalue()


def bad(word, fn, *a, **k):
    try:
        fn(*a, **k)
    except (S.Bad, ValueError, RuntimeError) as e:
        assert word in str(e), e
        return
    raise AssertionError("막지 못함: " + word)


def call(path, body=None, head=None, host=None, port=8791):
    q = urllib.request.Request("http://127.0.0.1:%d" % port + path, data=json.dumps(body).encode() if body is not None else None, headers=dict(head or {}, **({"Host": host} if host else {})))
    try:
        with urllib.request.urlopen(q, timeout=60) as r:
            call.head = r.headers
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def real_files():
    """실제 Blender 파일: 이으면 길이·카메라·사람이 그 파일대로 맞춰지고, 저장하면 다시 가져오고, 파일의 자리는 노드에 남지 않는다(Blender 는 흉내만 낸다)"""
    pid = E.create("실제 파일", [4])
    d, src, called = E.folder(pid), os.path.join(TMP, "내 장면.blend"), []
    open(src, "wb").write(b"BLENDER")
    info = {"file": "out/내_장면.blend", "scene": "Scene", "camera": "카메라", "cameras": ["카메라", "옆"], "start": 1, "end": 120, "fps": 24.0, "width": 1280, "height": 720, "engine": "BLENDER_EEVEE", "cuts": [], "people": [{"name": "때리는 사람", "height": 1.79}, {"name": "맞는 사람", "height": 1.85}], "lost": []}
    was = E.bridge, E.Job.film
    E.bridge = lambda p, do, /, **k: {"ok": True, "why": "", "info": json.loads(json.dumps(info))} if do == "blend" else was[0](p, do, **k)
    E.Job.film = lambda self, *a, **k: called.append(a)
    shots = lambda: E.read_json(os.path.join(d, "scene", "shots.json"))["shots"]  # noqa: E731

    def end(j):
        for _ in range(400):
            if j.state != "run":
                break
            time.sleep(0.02)
        assert j.state == "done", (j.state, j.error)

    def saved(more):                                                # Blender 에서 저장한 것처럼
        open(src, "ab").write(more)
        os.utime(src, (time.time() - 9, time.time() - 9 + len(called)))
        E.FOLLOWED.clear()
        n = len(E.Job.every)
        E.follow_real(pid)
        J = list(E.Job.every.values())[n:]
        for j in J:
            end(j)
        return len(J)
    try:
        end(E.link_real(pid, "s01", src))
        g, T = E.load(pid), shots()
        assert E.node_for(g, "block", "s01")["data"]["real"] == {"id": "r1"} and "내 장면" not in json.dumps(g, ensure_ascii=False), g
        assert T[0]["blend"] == {"file": "out/내_장면.blend", "scene": "Scene", "camera": "카메라", "start": 1, "end": 120, "fps": 24.0, "who": {"a": "때리는 사람", "b": "맞는 사람"}} and T[0]["sec"] == 5 and list(T[0]["frames"]) == ["first", "m1", "last"] and T[0]["cast"] == ["a", "b"], T
        assert [p["name"] for p in E.people_of(g)] == ["때리는 사람", "맞는 사람"] and called == [("stage", "preview", "real", "s01")] and E.fresh(pid) == ["s01"], (called, E.fresh(pid))
        assert '"s01"' not in open(os.path.join(d, "scene", "scene.py"), encoding="utf-8").read()      # 웹앱이 인형으로 짓지 않는다
        r = E.status(pid)["shots"]["s01"]["real"]
        assert r["name"] == "내 장면.blend" and r["sec"] == 5 and not r["ask"] and not r["late"] and TMP not in json.dumps(r, ensure_ascii=False), r
        E.plan_of(g)["shots"][0]["sec"] = 9                          # 길이는 파일이 정한다
        E.save(pid, g)
        assert E.plan_of(E.load(pid))["shots"][0]["sec"] == 5
        b = E.node_for(E.load(pid), "block", "s01")
        E.patch(pid, {"rev": 0, "nodes": [dict(b, data=dict(b["data"], real={"id": "r1", "src": "C:/Windows/x.blend"}))]})      # 밖에서 다른 파일로 바꿔 치지 못한다
        assert E.node_for(E.load(pid), "block", "s01")["data"]["real"] == {"id": "r1"} and E.links(pid)["r1"]["src"] == src
        assert saved(b"1") == 1 and len(called) == 2 and E.fresh(pid) == ["s01"] and saved(b"") in (0, 1)      # 저장하면 다시
        n = len(called)
        E.FOLLOWED.clear()
        E.follow_real(pid)
        assert len(called) == n                                     # 그대로면 다시 하지 않는다
        info["cuts"] = [{"camera": "카메라", "start": 1}, {"camera": "옆", "start": 49}]
        saved(b"22")
        assert len(called) == n and E.status(pid)["shots"]["s01"]["real"]["ask"]      # 카메라가 여러 번 바뀌면 그리기 전에 묻는다
        end(E.split_real(pid, "s01"))
        T = shots()
        assert [(s["blend"]["camera"], s["blend"]["start"], s["blend"]["end"], s["sec"]) for s in T] == [("카메라", 1, 48, 2), ("옆", 49, 120, 3)] and called[n:] == [("stage", "preview", "real", "s01"), ("stage", "preview", "real", "s02")], (T, called)
        end(E.pair_real(pid, "s01", {"a": "맞는 사람", "없는이": "x"}))
        assert shots()[0]["blend"]["who"] == {"a": "맞는 사람"} and shots()[0]["cast"] == ["a"] and called[-1] == ("stage", "real", "s01")
        E.drop_real(pid, "s02")
        assert "blend" not in shots()[1] and len(E.links(pid)) == 1 and os.path.exists(src) and '"s02"' in open(os.path.join(d, "scene", "scene.py"), encoding="utf-8").read()
        bad("찾지 못했습니다", E.link_real, pid, "s01", os.path.join(TMP, "없음.blend"))
        bad("찾지 못했습니다", E.link_real, pid, "s01", __file__)
    finally:
        E.bridge, E.Job.film = was

    # 켜져 있는 Blender: 창 제목 읽기, 연결 기능과 주고받기
    assert desk.read_title("* 장면 [C:\\일 [둘]\\장면.blend] — Blender 5.3.0") == ("C:\\일 [둘]\\장면.blend", True) and desk.read_title("장면 [D:\\a.blend] - Blender 4.2") == ("D:\\a.blend", False) and desk.read_title("(Unsaved) — Blender 5.3.0") == ("", False) and desk.read_title("Blender* [C:\\b.blend]") == ("C:\\b.blend", True)
    q = socket.socket()
    q.bind(("127.0.0.1", 0))
    q.listen(3)
    asked, desk.MCP = [], q.getsockname()[1]

    def blender():                                                  # 연결 기능을 흉내 낸 것. 답을 둘로 나눠 보낸다
        while True:
            try:
                c = q.accept()[0]
            except OSError:
                return
            asked.append(json.loads(c.recv(65536)))
            b = json.dumps({"status": "success", "result": {"executed": True, "result": "Info: 다른 말\n@@" + json.dumps({"pid": 1, "file": src, "playing": True})}}).encode()
            c.sendall(b[:40])
            time.sleep(0.05)
            c.sendall(b[40:])
            c.close()
    threading.Thread(target=blender, daemon=True).start()
    assert desk.ask_state()["file"] == src and asked[0]["type"] == "execute_code"
    bad("다른 파일이 떠 있습니다", desk.save_copy, os.path.join(TMP, "딴것.blend"), os.path.join(TMP, "x", "y.blend"))
    q.close()
    desk.MCP = 9
    bad("켜져 있지 않습니다", desk.save_copy, src, os.path.join(TMP, "x", "y.blend"))
    assert desk.ask_state() == {} and isinstance(desk.every(), list) and desk.recent([TMP], n=99) is not None and all(TMP not in x["path"] for x in desk.recent([TMP], n=99))      # 임시 폴더의 것은 권하지 않는다
    bad("창이 없습니다", desk.view, -1)


def main():
    os.makedirs(E.WORKS)
    pid = E.create("시험", [4, 3])
    d, g = E.folder(pid), E.load(pid)
    P = E.plan_of(g)
    assert [s["sec"] for s in P["shots"]] == [4, 3] and len(E.by_type(g, "look")) == 2 and len(E.refs_for(g, "s01")["place"]) == 1, P
    assert E.refs_for(g, "s01")["place"][0]["id"] == E.refs_for(g, "s02")["place"][0]["id"]      # 배경 노드 하나를 모든 화면이 함께 쓴다

    # 그래프 → 작업 폴더의 파일
    story = "비 오는 밤.\n두 사람이 마주 선다."
    E.by_type(g, "scenario")[0]["data"]["text"] = story
    E.by_type(g, "people")[0]["data"]["list"] = [{"id": "a", "name": "검은 코트", "word": "man", "sex": "m", "height": 1.82, "look": "a man in a black coat"}, {"id": "b", "name": "회색 정장", "word": "young man", "sex": "m", "height": 1.76, "look": "a young man in a grey suit"}]
    for s in P["shots"]:
        s.update(see="둘이 마주 선다", know="싸움이 난다", feel="긴장", why="둘의 거리를 보여 준다", act="The man throws a punch.", who=["a", "b"], pose="leaning in", place="a wet road.", light="street lamps")
    assert E.save(pid, g) and not E.save(pid, g)                       # 바뀐 것이 없으면 다시 쓰지 않는다
    T = E.read_json(os.path.join(d, "scene", "shots.json"))
    assert open(os.path.join(d, "scene", "scenario.md"), encoding="utf-8").read().strip() == story and (T["width"], T["height"]) == (1920, 1056)
    assert T["shots"][0]["place"] == "a wet road" and list(T["shots"][0]["pose"]["first"]) == ["a"], T["shots"][0]
    compile(open(os.path.join(d, "scene", "scene.py"), encoding="utf-8").read(), "scene.py", "exec")

    # 지문: 한 화면의 카메라를 바꾸면 그 화면만 다시 지어야 한다
    M = E.marks(pid)
    E.out_json(pid, "built", M)
    assert sorted(E.fresh(pid)) == ["s01", "s02"]
    E.node_for(g, "block", "s02")["data"]["camera"] = {"size": "close", "side": 20}
    P["shots"][0]["see"] = "보이는 것만 고쳤다"
    E.save(pid, g)
    assert E.fresh(pid) == ["s01"], (M, E.marks(pid))

    # 레퍼런스 파일
    a, b = S.store(pid, "캡처 1.png", data=png()), S.store(pid, "캡처 1.png", data=png((9, 200, 9)))
    assert (a["file"], b["file"], S.store(pid, "캡처 1.png", data=png())["file"]) == ("refs/캡처_1.png", "refs/캡처_1_1.png", "refs/캡처_1.png")
    bad("그림으로 읽을 수 없는", S.store, pid, "깨짐.png", data=b"not a picture")
    bad("넣을 수 없는 파일", S.store, pid, "나쁜것.exe", data=b"MZ")
    bad("작품 폴더 밖", S.inside, pid, "../../settings.json")
    clip = os.path.join(TMP, "영상.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=blue:size=320x180:rate=24:duration=1", "-pix_fmt", "yuv420p", clip], check=True)
    v = S.store(pid, "영상.mp4", src=clip)
    assert v["kind"] == "clip" and os.path.exists(os.path.join(d, v["thumb"]))
    fbx = S.store(pid, "Cross Punch.fbx", data=b"Kaydara FBX Binary")

    # 동작 파일: 미리보기 그림을 함께 넘기고, 첫 사람이 따라 한다. 둘째 사람은 서 있는다
    R = E.refs_for(g, "s01")
    R["motion"][0]["data"]["items"] = [dict(fbx, pic=a["file"], clip="refs/x.mp4", sec=2)]
    R["place"][0]["data"]["items"] = [b]
    E.save(pid, g)
    refs = E.read_json(os.path.join(d, "scene", "refs.json"))
    assert [x["file"] for x in refs["s01"]["motion"]] == [a["file"], fbx["file"]] and refs["s02"]["place"] == [{"file": b["file"]}], refs
    code = open(os.path.join(d, "scene", "scene.py"), encoding="utf-8").read()
    stage = json.loads(code.split("D = json.loads('''")[1].split("''')")[0].replace("\\\\", "\\"))
    assert [(p["who"], p["do"]) for p in stage["s01"]["people"]] == [("a", "mocap"), ("b", "stand")] and stage["s02"]["people"][0]["do"] == "stand", stage

    # 승인 차례: 샷 표 → 빈 칸이 있으면 막힘 → 없이 → 레퍼런스 → 그 화면의 기준 이미지
    st = E.status(pid)["shots"]["s01"]
    assert st["shots"] == "없음" and st["lack"] == ["표정", "카메라 구도"], st
    assert not E.approve(pid, ["refs"], ["s01"], "좋아요")["ok"]
    assert E.approve(pid, ["shots"], [], "이대로")["ok"]
    g["skip"] = {"s01": ["face", "camera"]}
    E.save(pid, g)
    r = E.approve(pid, ["refs"], ["s01"], "이걸로")
    assert r["ok"], r
    own = os.path.join(d, a["file"])
    assert E.bridge(pid, "look", sid="s01", file=own, own=True, said="이 그림으로")["ok"]
    st = E.status(pid)
    assert st["shots"]["s01"]["look"] == "" and st["shots"]["s02"]["look"] == "없음" and "out/look/s01-look.png" in st["v"], st["shots"]
    P["shots"][0]["sec"] = 6
    E.save(pid, g)
    assert E.status(pid)["shots"]["s01"]["shots"] == "바뀜"              # 길이를 바꾸면 샷 표를 다시 승인받는다
    assert "이 그림으로" in json.dumps(E.bridge(pid, "history"), ensure_ascii=False)

    # 연출안 넣기: 꼴이 어긋난 값은 빼거나 고치고, 화면 수에 맞춰 노드를 맞추고, 동작은 보관함에서 찾아 넣는다
    E.SHELF = os.path.join(TMP, "보관함")
    os.makedirs(E.SHELF)
    open(os.path.join(E.SHELF, "Cross Punch.fbx"), "wb").write(b"Kaydara FBX Binary")
    P2 = E.create("연출안", [4])
    d2 = E.folder(P2)
    say = plans.apply(P2, {"people": [{"id": "A", "name": "검은 코트", "word": "man", "sex": "m", "height": 1.82, "look": "x"}, {"id": "사람 둘", "word": "young man", "sex": "male", "height": "큰 키"}], "look": "anime", "shots": [
        {"sec": 90, "see": "주먹", "why": "w", "who": ["A", "사람 둘"], "camera": {"size": "full", "side": 700, "push": "0.5", "follow": True, "마법": 1}, "people": [{"who": "A", "x": -0.5, "yaw": 90, "do": "motion", "motion": "a cross punch"}, {"who": "사람 둘", "x": 0.5, "yaw": -90, "do": "hit", "lookat": "A"}], "things": [{"kind": "car", "x": 1}, {"kind": "용"}]},
        {"sec": "없음", "see": "얼굴", "why": "w", "who": ["A"], "camera": {"eye": [0, -3, 1.6], "look": [0, 0, 1.5], "path": [[0, 0, -3, 1.6], [2, 1, -3, 1.6]]}, "people": [{"who": "A", "do": "motion", "motion": "backflip"}]}, {"see": "끝", "why": "w", "people": [{"who": "A", "do": "keys", "keys": [{"t": 0, "head": [0, 0, 30]}, {"t": 1, "head": [0, 0, 0], "__import__": 1}]}]}]}, "Claude")
    G = E.load(P2)
    X, ppl = E.plan_of(G), E.people_of(G)
    b1, b2, b3 = [E.node_for(G, "block", i)["data"] for i in ("s01", "s02", "s03")]
    assert [s["sec"] for s in X["shots"]] == [90, 4, 4] and [p["id"] for p in ppl] == ["a", "b"] and ppl[1]["height"] == 1.7 and X["look"] == "anime", (X["shots"], ppl)
    assert b1["camera"] == {"size": "full", "side": 180, "on": "all", "push": 0.5, "follow": True} and b2["camera"]["mode"] == "free" and len(b2["camera"]["path"]) == 2, (b1["camera"], b2["camera"])
    assert b1["stage"]["people"][0]["do"] == "mocap" and b1["stage"]["people"][1] == {"who": "b", "x": 0.5, "y": 0, "yaw": -90, "do": "hit", "lookat": "a"} and [t["kind"] for t in b1["stage"]["things"]] == ["car"], b1
    assert b3["stage"]["people"][0]["keys"][1] == {"t": 1, "head": [0, 0, 0]} and any("용" in x for x in say) and any("backflip" in x for x in say) and any("마법" in x for x in say), say
    assert E.refs_for(G, "s01")["motion"][0]["data"]["items"][0]["file"] == "refs/Cross_Punch.fbx" and E.refs_for(G, "s02")["motion"][0]["data"]["search"] == "backflip" and G["by"]["who"] == "Claude"
    code = open(os.path.join(d2, "scene", "scene.py"), encoding="utf-8").read()
    compile(code, "scene.py", "exec")
    T2 = E.read_json(os.path.join(d2, "scene", "shots.json"))["shots"]
    assert len(T2[0]["frames"]) == 21 and T2[0]["camera"]["follow"] == "a", T2[0]      # 90초 화면은 4.5초마다 사진을 묶는다
    assert plans.apply(P2, {"shots": [{"sec": 2, "see": "하나만", "why": "w"}]}) == [] and len(E.by_type(E.load(P2), "real")) == 1 and len(E.people_of(E.load(P2))) == 2
    bad("shots", plans.apply, P2, {"people": []})
    bad("찾지 못했습니다", plans.read, "알겠습니다")
    assert plans.read('답입니다\n```json\n{"shots": [{"see": "x"},]}\n```')["shots"] == [{"see": "x"}] and "비 오는" not in plans.request(P2) and "cross" in plans.guide().lower()

    # 총 재생 시간: 정한 값은 남고, 이상한 값은 버리고, 연출안을 모두 더한 시간이 다르면 알려 준다
    P3 = E.create("총 시간", [4, 4, 2], 10)
    assert E.plan_of(E.load(P3))["total"] == plans.current(P3)["total"] == 10 and "총 재생 시간 10초" in plans.request(P3) and "총 재생 시간" not in plans.request(P2) and "total" not in plans.current(P2)
    assert plans.apply(P3, {"shots": [{"sec": 3, "see": "가", "why": "w"}, {"sec": 7, "see": "나", "why": "w"}]}) == [] and any("정하신 총 재생 시간은 10초" in x for x in plans.apply(P3, {"shots": [{"sec": 3, "see": "가", "why": "w"}]}))
    assert E.plan_of(E.load(P3))["total"] == 10 and next(w for w in E.works() if w["id"] == P3)["sec"] == 3
    assert [E.total_of(x) for x in (12.4, True, "10", float("nan"), -3, 1e12, None)] == [12] + [None] * 6
    for x, y in ((25, 25), ("몰래", None), (1e30, None)):
        n3 = E.by_type(E.load(P3), "plan")[0]
        E.patch(P3, {"rev": 0, "nodes": [dict(n3, data=dict(n3["data"], total=x))]})
        assert E.plan_of(E.load(P3)).get("total") == y, (x, E.plan_of(E.load(P3)).get("total"))

    # 여럿이 함께 고치기: 바뀐 노드만 합치고, 다른 사람이 고친 것은 지우지 않는다
    g1 = E.load(P2)
    sc, cast = E.by_type(g1, "scenario")[0], E.by_type(g1, "people")[0]
    r1 = E.patch(P2, {"rev": g1["rev"], "nodes": [dict(sc, data={"text": "첫 사람이 쓴 이야기"})]})
    r2 = E.patch(P2, {"rev": g1["rev"], "nodes": [dict(cast, data={"list": []}), {"id": "나쁨", "type": "ref", "data": {}}, {"id": "n99", "type": "프로그램", "data": {}}]})
    g2 = E.load(P2)
    assert "graph" not in r1 and r2["graph"]["rev"] == r2["rev"] == E.touched(P2) and E.by_type(g2, "scenario")[0]["data"]["text"] == "첫 사람이 쓴 이야기" and E.people_of(g2) == [] and len(g2["nodes"]) == len(g1["nodes"]), r2
    v = E.patch(P2, {"rev": r2["rev"], "top": {"view": {"x": 5, "y": 5, "k": 1}}})
    assert v["rev"] == r2["rev"] and not v["changed"]                   # 보는 자리만 옮긴 것은 다른 사람의 화면을 흔들지 않는다

    # 화면에서 온 값: 번호와 파일 이름에 꺾쇠나 따옴표가 섞이면 받지 않고, 사람이 쓴 글은 그대로 둔다
    bad_ = '"><img src=x onerror=alert(1)>'
    E.patch(P2, {"rev": 0, "nodes": [{"id": "n70", "type": "real", "x": 1, "y": 1, "data": {"sid": bad_}}, {"id": "n71", "type": "ref", "x": 1, "y": 1, "data": {"kind": "motion", "say": bad_, "text": "", "items": [{"file": "refs/" + bad_, "name": bad_}, {"link": "javascript:alert(1)"}, {"file": "refs/../../x"}]}},
                                         dict(cast, data={"list": [{"id": "a", "name": bad_, "front": bad_, "height": bad_}, {"id": bad_, "name": "x"}]}), {"id": "n72", "type": "plan", "x": 1, "y": 1, "data": {"shots": [{"id": bad_, "sec": 1, "who": []}], "ratio": "16:9", "look": "real"}}], "tie": [{"from": "n70", "out": bad_, "to": "n71", "in": "x"}], "top": {"skip": {bad_: [bad_]}}})
    g3 = {n["id"]: n for n in E.load(P2)["nodes"]}
    assert "n70" not in g3 and "n72" not in g3 and g3["n71"]["data"]["say"] == bad_ and g3["n71"]["data"]["items"] == [{"file": "", "name": bad_}] and g3[cast["id"]]["data"]["list"] == [{"id": "a", "name": bad_, "front": "", "height": ""}], g3["n71"]
    E.patch(P2, {"rev": 0, "gone": ["n71"], "nodes": [dict(cast, data={"list": []})]})

    # 자세와 표정의 글: 사람마다, 처음과 끝. 사람을 안 적으면 첫 사람
    assert E.poses("a: jaw tight; b: head down -> glaring up", ["a", "b"], ["running"], ("first", "last")) == {"first": {"a": "jaw tight, running", "b": "head down"}, "last": {"a": "jaw tight, running", "b": "glaring up"}}
    assert E.poses("calm, note: x", ["a"], [], ("first",)) == {"first": {"a": "calm, note: x"}} and E.poses("x", [], [], ("first",)) == {}

    assert E.steady_view("0,0,1,0,1,0,0,0,1;0,1,1,0,1,0,0,0,1") and not E.steady_view("0,0,1,0,1,0,0,0,1;0,5,1,0,1,0,0,0,1") and not E.steady_view("0,0,1,0,1,0,0,0,1;0,0,1,1,0,0,0,0,1") and E.steady_view("")      # 카메라가 거의 그대로인가

    # 심사: 정해진 항목의 답을 점수로. 잘못이 없으면 다시 그리지 않는다(7점부터)
    fine = {"people": 2, "place": "yes", "hands": "fine", "faces": "fine", "mood": "yes", "strange": "no", "why": "좋습니다"}
    assert E.points(fine, 2) == {"score": 9, "problems": []} and E.points(dict(fine, place="no"), 2)["score"] == 7 and E.points(dict(fine, mood="no", why="웃고 있음"), 2) == {"score": 6, "problems": ["표정이 장면과 맞지 않음", "웃고 있음"]}
    assert E.points(fine, 1)["score"] == 3 and E.points(dict(fine, faces="broken", hands="broken"), 2)["score"] == 4 and E.points(dict(fine, hands="not visible", place="roughly"), 2)["score"] == 8

    alike_ = {"person": "same", "clothes": "same", "hair": "same", "stain": "none or in both", "place": "same", "why": ""}      # 처음과 끝 사진 견주기
    assert E.weigh(alike_, E.APART) == {"score": 9, "problems": []} and E.weigh(dict(alike_, stain="only in one", why="소매의 피"), E.APART) == {"score": 6, "problems": ["피나 얼룩이 한쪽에만 있음", "소매의 피"]}

    # 얼굴 후보 고르기: 보는 쪽이 BLOCKOUT 과 다르거나 머리가 길어진 것은 버리고, 맞는 것이 없으면 그 사람을 알려 준다
    d2, asked_, real_ask = E.folder(P2), [], ai.ask
    E.patch(P2, {"rev": 0, "nodes": [dict(cast, data={"list": [{"id": "a", "word": "man"}, {"id": "b", "word": "woman"}]})]})
    E.write_text(os.path.join(d2, "out", "guide", "facts.json"), json.dumps({"s01": {"last": {"a": {"angle": 30, "side": "left", "head_h": .4}, "b": {"angle": 80, "side": "right", "head_h": .05}}}}))
    say_ = {"a1": ("right", "same", 9), "a2": ("left", "longer", 9), "a3": ("camera", "same", 8), "b1": ("left", "same", 9)}

    def fake_ask(q, system, image=None, **k):
        asked_.append(os.path.basename(image[1]))
        a, b, c = say_[os.path.basename(image[1])[:2]]
        return json.dumps({"looks": a, "hair": b, "same": c, "neck": 9})
    ai.ask = fake_ask
    try:
        rank_ = [("a", "a1.png", False), ("a", "a2.png", False), ("a", "a3.png", False), ("a", "a4.png", True), ("b", "b1.png", False)]
        assert E.pick_heads(P2, "s01", "s01_last", rank_) == (["a3.png"], ["b"]) and asked_ == ["a1.png", "a2.png", "a3.png", "b1.png"], asked_
        assert E.pick_heads(P2, "s01", "s01_last", rank_[:2]) == ([], ["a"]) and E.pick_heads(P2, "s01", "s01_last", rank_[:2] + rank_[4:], strict=False) == (["a2.png"], [])      # 두 번째에는 아쉬운 대로. 멀리 있는 얼굴은 그냥 둔다

        def gone_(*a, **k):
            raise RuntimeError("닿지 않습니다")
        ai.ask = gone_
        assert E.pick_heads(P2, "s01", "s01_last", rank_) is None
    finally:
        ai.ask = real_ask
        os.remove(os.path.join(d2, "out", "guide", "facts.json"))
        E.patch(P2, {"rev": 0, "nodes": [dict(cast, data={"list": []})]})

    # 이어지는 바탕 소리: 모든 화면에 함께 있는 것만
    talk_ = lambda *x: {"nodes": [{"type": "plan", "data": {"shots": [{"sound": a, "place": b} for a, b in x]}}]}  # noqa: E731
    assert E.ambience(talk_(("heavy rain on asphalt, distant thunder", ""), ("a punch, rain", ""), ("breathing", "a road in heavy rain"))) == "heavy rain on asphalt"
    assert E.ambience(talk_(("rain", ""), ("a clock ticking", "a dry room"))) == "" and E.ambience(talk_(("training shoes, brainstorm", ""),)) == ""

    # 끝 사진이 있어야 하는 모델: BLOCKOUT 을 따라가지 않는 것만. 작품 번호에는 이 컴퓨터의 두 글자가 들어간다(서버의 입력 폴더를 함께 쓴다)
    reals = lambda e, g=None: [{"id": "n1", "type": "real", "data": {"sid": "s01", **({"engine": e} if e else {})}}, {"id": "n2", "type": "real", "data": {"sid": "s02"}}]  # noqa: E731
    assert E.ends({"nodes": reals("wan22"), "engine": "comfy"}) == {"s01": "wan22draft"} and E.ends({"nodes": reals("fun22"), "engine": "ltx25"}) == {"s02": "ltxdraft"} and E.ends({"nodes": reals("")}) == {}
    assert re.match(r"^f\d{4}[a-z]{2}[a-z]$", P2) and P2[5:7] == E.seat() and len(E.seat()) == 2, P2

    # 예전 판의 작품을 열면 '화면 수와 초' 노드가 생긴다
    g2["nodes"] = [n for n in g2["nodes"] if n["type"] != "cut"]
    g2["links"] = [x for x in g2["links"] if x["in"] != "cut"]
    E.save(P2, g2)
    assert len(E.by_type(E.load(P2), "cut")) == 1

    # AI 초안의 자리: 마주 보기, 같은 장소면 물건과 자리를 이어받기, 앉으면 의자
    seen, cam = [], {"camera": {"side": -90}}
    x = ai.spots(dict(cam, who=["a", "b"], place="a small cafe", doing={}), {"stand": "facing each other", "set": ["lamp behind left", "dragon behind"]}, {"a": "a", "b": "b"}, seen)
    assert [(p["x"], p["yaw"]) for p in x["people"]] == [(-0.6, 90), (0.6, -90)] and [t["kind"] for t in x["things"]] == ["lamp"] and x["things"][0]["y"] > 3, x
    y = ai.spots(dict(cam, who=["b"], place="a small cafe", doing={"b": {"do": "sit"}}), {"stand": "alone", "set": ["car behind"]}, {"a": "a", "b": "b"}, seen)
    assert (y["people"][0]["x"], y["people"][0]["yaw"]) == (0.6, -90) and [t["kind"] for t in y["things"]] == ["lamp", "chair"], y

    # 로컬 모델: 카드마다 쓰는 워크플로우가 있고, 한 번에 만들 수 있는 길이를 넘으면 까닭을 말한다. 내 워크플로우도 더한다
    F, C = local.flows(), local.cards(1280, 704, 848, 464)
    for m in local.MODELS:
        for q in ("draft", "final"):
            c = C.get(m[q]) or {"how": "comfy"}
            assert m[q] in ("draft", "realmove") or m[q] in C, m[q]
            assert c["how"] != "flow" or set(k.split(".")[0] for k in c["set"]) <= set(F[c["file"][6:-5]]), (m["id"], q)
    bad("5초까지", E.make_video, pid, "s01", "wan22", "draft")
    local.MINE = os.path.join(TMP, "내모델")
    mine = local.add("나의 모델", F["wan22draft"])
    assert set(mine["set"].values()) >= {"first", "last", "prompt", "w", "h", "n", "seed"} and local.card(mine["id"], "final", None)[1]["name"] == "나의 모델", mine
    bad("API", local.add, "잘못", {"nodes": []})
    bad("LoadImage", local.add, "글만", {"1": {"class_type": "SaveVideo", "inputs": {}}})

    # H3: 크기는 32 의 배수, 허가 표시 없이는 만들지 않는다
    for k, c in h3.cards(1280, 704, 848, 464).items():
        assert all(v % 32 == 0 for v in c["size"]) and set(q.split(".")[0] for q in c["set"]) <= set(h3.flows()[k]), (k, c)
    bad("허가", S.post, "/api/p/%s/run" % pid, {"what": "video", "sid": "s01", "model": "h3"})

    real_files()

    # 이 컴퓨터의 이 화면에서 부른 것만
    w = S.Server(("127.0.0.1", 8791), S.Web)
    threading.Thread(target=w.serve_forever, daemon=True).start()
    assert call("/api/projects")[0] == 200 and pid in call("/api/projects")[1].decode()
    assert call("/api/projects", {"title": "몰래"})[0] == 403 and call("/api/projects", host="evil.example")[0] == 403
    assert call("/f/%s/%s" % (pid, urllib.parse.quote(a["file"])))[0] == 200 and call("/f/%s/..%%2f..%%2fsettings.json" % pid)[0] == 404 and call("/..%2fserver.py")[0] == 403
    c, t = call("/api/p/%s/approve" % pid, {"what": ["block"], "on": ["s01"]}, {"X-Blockout": "1"})
    assert c == 400 and "멈춤" not in t.decode()[:12], t.decode()        # 짓지 않은 화면은 승인되지 않는다

    # 함께 쓰기의 문: 코드가 맞아야 들어오고, 주인만 하는 일과 원본 동작 파일에는 닿지 못한다
    X1 = {"X-Blockout": "1"}
    assert not share.allowed("203.0.113.7") and share.allowed("100.100.3.4") and not share.allowed("100.200.3.4") and not share.allowed("8.8.8.8")
    assert call("/api/share", {"on": True}, X1)[0] == 200
    out = lambda path, body=None, **h: call(path, body, dict(X1, **h), port=8792)  # noqa: E731
    try:
        assert "들어가기" in out("/")[1].decode() and out("/app.js")[1][:9] == b"<!doctype" and out("/api/projects")[0] == 401 and out("/f/%s/%s" % (pid, urllib.parse.quote(a["file"])))[0] == 401
        assert out("/api/join", {"code": "틀림", "name": "손님"})[0] == 400 and out("/api/projects", {"title": "몰래"})[0] == 401
        assert out("/api/join", {"code": share.ON["code"].lower(), "name": "민수"})[0] == 200 and "HttpOnly" in call.head["Set-Cookie"]
        k = {"Cookie": call.head["Set-Cookie"].split(";")[0]}
        me = json.loads(out("/api/me", **k)[1])
        assert me["name"] == "민수" and not me["host"] and "share" not in me and out("/api/projects", **k)[0] == 200 and out("/f/%s/%s" % (pid, urllib.parse.quote(a["file"])), **k)[0] == 200
        assert [out(x, y, **k)[0] for x, y in (("/api/settings", {"h3_ok": True}), ("/api/share", {"on": True}), ("/api/p/%s/open" % pid, {"what": "folder"}), ("/api/p/%s/bring" % pid, {"name": "x"}), ("/api/p/%s/blender" % pid, {"do": "show"}), ("/api/p/%s/real" % pid, {"do": "link", "sid": "s01", "file": "x.blend"}), ("/api/blender", None), ("/api/downloads", None), ("/f/%s/%s" % (pid, urllib.parse.quote(fbx["file"])), None), ("/f/%s/scene/scene.py" % pid, None))] == [403] * 10
        assert call("/api/projects", None, k, "evil.example", 8792)[0] == 403 and call("/api/p/%s/patch" % P2, {}, k, port=8792)[0] == 403      # 다른 웹 페이지가 부른 것
        assert out("/api/p/%s/patch" % P2, {"rev": 0, "top": {"title": "민수가 고침"}}, **k)[0] == 200 and E.load(P2)["title"] == "민수가 고침"
        out("/api/p/%s/approve" % P2, {"what": ["shots"], "on": [], "said": "좋아요"}, **k)
        assert "좋아요 · 민수" in json.dumps(E.bridge(P2, "history"), ensure_ascii=False)
        call("/api/share", {"on": True, "role": "view"}, X1)
        assert out("/api/projects", **k)[0] == 200 and out("/api/p/%s/patch" % P2, {"rev": 0}, **k)[0] == 403
        for _ in range(12):
            out("/api/join", {"code": "틀림"})
        assert out("/api/join", {"code": share.ON["code"], "name": "늦음"})[0] == 400      # 여러 번 틀리면 잠시 막는다
        # 링크는 그대로: 껐다 켜도, 웹앱을 다시 켜도 같은 코드. 들어와 있던 사람은 나간다. 새 링크로 바꾸면 전 코드는 못 쓴다
        code = share.ON["code"]
        call("/api/share", {"on": False}, X1)
        assert not share.ON["on"] and share.ON["code"] == "" and S.settings()["share"] == {"on": False, "role": "edit", "code": code} and share.guest(k["Cookie"]) is None and S.resume() == ""
        call("/api/share", {"on": True, "role": "view"}, X1)
        assert share.ON["code"] == code and share.links() == [x for x in share.links() if x["url"].endswith("?join=" + code)]
        S.DOOR["server"].shutdown()
        S.DOOR["server"].server_close()
        S.DOOR["server"], share.ON["on"], share.ON["code"] = None, False, ""      # 웹앱이 꺼졌다 켜진 것처럼
        assert "이어서" in S.resume() and share.ON["on"] and share.ON["code"] == code and share.ON["role"] == "view" and out("/ping")[0] == 200
        share.WRONG.clear()
        call("/api/share", {"on": True, "fresh": True}, X1)
        assert share.ON["code"] != code and out("/api/join", {"code": code, "name": "옛 링크"})[0] == 400 and out("/api/join", {"code": share.ON["code"], "name": "새 링크"})[0] == 200
        assert share.turn(True, 8792, "edit", "짧음")["on"] and "code" not in json.loads(out("/api/me")[1] or b"{}")
    finally:
        call("/api/share", {"on": False}, X1)
    assert share.guest("blockout=x") is None and not share.ON["on"]
    S.settings(share={"on": False, "role": "edit", "code": "<script>1"})      # 설정이 망가졌으면 새 코드로
    assert len(share.turn(True, 8792, "edit", S.settings()["share"]["code"])["links"]) == len(share.places()) and "<" not in share.ON["code"] and len(share.ON["code"]) == 10
    share.turn(False, 8792)

    # Docker 안에서: 바깥 주소는 적어 준 것을 쓰고, 이 컴퓨터의 창을 여는 일은 까닭을 말한다. 밖에서는 전과 같다
    assert not S.link.BOX and not share.TOLD and share.places() == [x for x in share.places() if x[1] in (share.mine("192.0.2.1"), share.mine("100.100.100.100"))]
    S.link.BOX, share.TOLD = True, ["192.168.0.50", "100.99.1.2"]
    try:
        assert share.places() == [("같은 네트워크", "192.168.0.50"), ("밖에서 (Tailscale)", "100.99.1.2")] and share.allowed("172.18.0.1")
        for do, k in (("open", {"what": "folder"}), ("open", {"what": "blender"}), ("real", {"do": "pick"})):
            bad("Docker 안에서는", S.post, "/api/p/%s/%s" % (pid, do), k)
        bad("blend 폴더", S.desk.open_file, "/studio/blend/장면.blend")
        share.TOLD = []
        bad("SHARE_IP", S.door, True)
    finally:
        S.link.BOX, share.TOLD = False, []
    w.shutdown()
    print("통과: 작품 만들기, 작업 폴더, 화면마다 지은 표시, 레퍼런스 파일, 승인 차례, 연출안, 함께 고치기, 자리 초안, 로컬 모델, H3 허가, 실제 Blender 파일, 함께 쓰기의 문, 바깥 막기")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
