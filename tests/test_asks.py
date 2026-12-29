# -*- coding: utf-8 -*-
"""'기준 이미지 만들기'를 Claude 대화에 맡기는 길의 시험. GPU 를 쓰지 않는다: GPU 서버 대신 가짜 ComfyUI 가 색칠한 그림을 돌려준다. 두 갈래를 함께 돌린다(약 35초).   python tests/test_asks.py
기다리는 대화가 없으면 바로 그리기 → 맡기기 → 무엇을 그릴지 받기 → 그리기 → 틀린 부탁 돌려받기 → 고쳐 그리기 → 후보 넣기 → 승인은 사용자만 → 멈추기 → 손님의 단추 → 대화가 닫혔을 때."""
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="맡기기 시험 ")
PART = int(sys.argv[1]) if len(sys.argv) > 1 else 0                   # 0 = 두 갈래를 함께 부르기
PORT, FAKE = 8860 + 2 * PART, 8861 + 2 * PART
os.environ.update(BLOCKOUT_WORKS=os.path.join(TMP, "작품"), COMFYUI_URL="http://127.0.0.1:%d" % FAKE, BLOCKOUT_LLM="", BLOCKOUT_DOOR="127.0.0.1", BLOCKOUT_URL="http://127.0.0.1:%d" % PORT, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
sys.path.insert(0, APP)
sys.argv = ["server.py", str(PORT)]
import asks  # noqa: E402
import engine as E  # noqa: E402
import server as S  # noqa: E402
from PIL import Image  # noqa: E402

NODES = json.load(open(os.path.join(APP, "tests", "comfy_nodes.json"), encoding="utf-8"))      # GPU 서버의 실제 노드 규격에서 쓰는 것만 줄인 것
SENT, UP, EARS = [], {}, []                                         # 올라온 작업들 · 올라온 그림 · 기다리기 명령들
SLOW = {"sec": 0.0}                                                 # 그리는 데 걸리는 척
nap = time.sleep
time.sleep = lambda s: nap(min(s, 0.2))                              # 웹앱이 GPU 서버를 살피는 사이를 줄인다(시험을 빨리 끝내려고)


def png(tone=(90, 90, 90), size=(640, 360)):
    b = io.BytesIO()
    Image.new("RGB", size, tone).save(b, "PNG")
    return b.getvalue()


class Comfy(http.server.BaseHTTPRequestHandler):
    """가짜 GPU 서버: 올리기, 접수, 대기열, 결과"""
    def log_message(self, *a):
        pass

    def out(self, x, kind="application/json"):
        b = x if isinstance(x, bytes) else json.dumps(x).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        run = [i for i, x in enumerate(SENT) if not x["dead"] and time.time() - x["t"] < SLOW["sec"]]
        if u.path == "/object_info":
            return self.out(dict(NODES, LoadImage={"input": {"required": {"image": [sorted(UP), {}]}}, "output": ["IMAGE", "MASK"]}))
        if u.path == "/queue":
            return self.out({"queue_running": [[0, "p%d" % i] for i in run[:1]], "queue_pending": [[0, "p%d" % i] for i in run[1:]]})
        if u.path.startswith("/history/"):
            i = int(u.path.rsplit("/p", 1)[1])
            return self.out({} if i in run else {"p%d" % i: {"status": {"completed": True, "status_str": "success", "messages": []}, "outputs": {k: {"images": [{"filename": n["inputs"]["filename_prefix"].split("/")[1] + "_00001_.png", "subfolder": n["inputs"]["filename_prefix"].split("/")[0], "type": "output"}]} for k, n in SENT[i]["g"].items() if n["class_type"] == "SaveImage"}}})
        if u.path == "/view":
            return self.out(png((40 + 40 * int((re.search(r"_c(\d)", q["filename"]) or [0, 0])[1]), 90, 60), (1392, 752)), "image/png")
        self.send_error(404)

    def do_POST(self):
        b = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/upload/image":
            name = re.search(rb'filename="([^"]+)"', b)[1].decode()
            UP[name] = b.split(b"\r\n\r\n", 1)[1].split(b"\r\n--")[0]
            return self.out({"name": name})
        if self.path == "/prompt":
            SENT.append({"g": json.loads(b)["prompt"], "t": time.time(), "dead": False})
            return self.out({"prompt_id": "p%d" % (len(SENT) - 1)})
        if self.path in ("/interrupt", "/queue"):
            for x in SENT:
                x["dead"] = True
            return self.out({})
        self.send_error(404)


def claude(*a, ok=True):
    """studio.py 를 진짜로 부른다(Claude 가 하는 그대로)"""
    r = subprocess.run([sys.executable, os.path.join(APP, "studio.py"), *a], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert (r.returncode == 0) == ok, (a, r.stdout, r.stderr)
    return r.stdout + r.stderr


def ear():
    """뒤에서 기다리기. 맡길 수 있게 될 때까지 잠깐 본다"""
    q = subprocess.Popen([sys.executable, os.path.join(APP, "studio.py"), "listen"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    EARS.append(q)
    asks.NOW["heard"] = 0
    until(lambda: asks.NOW["heard"] or q.poll() is not None)
    return q


def heard(q):
    """기다리던 명령이 끝나며 적은 것"""
    try:
        return q.communicate(timeout=12)[0]
    except subprocess.TimeoutExpired:
        q.kill()
        raise AssertionError("단추가 전해지지 않음: %s" % [(j.sid, j.state, j.error, j.now) for j in E.Job.every.values()][-3:])


def until(fn, sec=20):
    t = time.time()
    while time.time() - t < sec:
        if fn():
            return True
        time.sleep(0.05)
    raise AssertionError("기다려도 되지 않음")


def press(pid, sid="s01", me=None, **k):
    return S.post("/api/p/%s/run" % pid, dict(k, what="look", sid=sid), me=me)


def over(job):
    j = E.Job.every[job]
    until(lambda: j.state != "run")
    return j


def looks(pid, sid="s01"):
    return [r for r in E.results(pid) if r["kind"] == "look" and r["sid"] == sid]


def ask(x):
    """그릴 것을 파일로"""
    f = os.path.join(TMP, "그림.json")
    open(f, "w", encoding="utf-8").write(json.dumps(x, ensure_ascii=False))
    return f


def ready():
    """가짜 GPU 서버와 웹앱을 켜고, 두 화면짜리 작품을 만든다"""
    for port, h in ((FAKE, Comfy), (PORT, S.Web)):
        threading.Thread(target=S.Server(("127.0.0.1", port), h).serve_forever, daemon=True).start()
    os.makedirs(E.WORKS)
    pid = E.create("빗속", [3, 4])
    d, g = E.folder(pid), E.load(pid)
    E.by_type(g, "scenario")[0]["data"]["text"] = "비 오는 밤, 두 사람이 마주 선다."
    E.by_type(g, "people")[0]["data"]["list"] = [{"id": "a", "name": "검은 코트", "word": "man", "sex": "m", "height": 1.82, "look": "a man in a black coat"}]
    for s in E.plan_of(g)["shots"]:
        s.update(see="남자가 서 있다", why="혼자라는 것을 보여 준다", who=["a"], place="a wet road", light="street lamps", act="He stands.")
    R = E.refs_for(g, "s01")
    R["place"][0]["data"]["items"] = [S.store(pid, "길.png", data=png())]
    R["face"][0]["data"].update(say="울음을 참는 얼굴", text="holding back tears")
    E.node_for(g, "look", "s01")["data"]["say"] = "선글라스는 빼 줘"
    g["skip"] = {"s01": ["motion", "camera"]}
    E.save(pid, g)
    os.makedirs(os.path.join(d, "out", "ref"), exist_ok=True)
    open(os.path.join(d, "out", "ref", "a-front.png"), "wb").write(png((200, 150, 120), (832, 1248)))
    return pid


def draws():
    """맡기고, 그리고, 고치고, 넣고, 고르고, 멈추기"""
    pid = ready()
    d = E.folder(pid)

    # 승인받지 않은 화면은 맡겨도 시작하지 않는다
    q = ear()
    j = over(press(pid)["job"])
    assert j.state == "error" and "샷 표" in j.error and q.poll() is None and not SENT, j.error
    assert E.approve(pid, ["shots"], [], "이대로")["ok"] and E.approve(pid, ["refs"], ["s01"], "이걸로")["ok"]
    assert json.loads(urllib.request.urlopen("http://127.0.0.1:%d/api/p/%s/live" % (PORT, pid)).read())["claude"] is True

    # 맡기기: 기다리던 명령이 무엇을 그릴지 적고 끝난다
    r = press(pid)
    job, said = r["job"], heard(q)
    assert r["claude"] and q.returncode == 0 and all(x in said for x in (job, "두 사람이 마주 선다", "남자가 서 있다", '"울음을 참는 얼굴"', "holding back tears", "선글라스는 빼 줘", "refs/길.png", "out/ref/a-front.png", "없이 하기로 함", "film footage")), said
    assert all(os.path.exists(p) for p in re.findall(r"\S*맡기기 시험 [^\n]*?\.png", said)), said
    j = E.Job.every[job]
    assert j.state == "run" and j.view()["steps"][1]["state"] == "run" and asks.alive()
    try:                                                            # 같은 화면을 두 번 누르면 막는다
        press(pid)
        raise AssertionError("두 번 맡겨짐")
    except ValueError as e:
        assert "이미 돌고" in str(e)
    claude("say", job, "레퍼런스를 보는 중")
    assert j.view()["now"] == "레퍼런스를 보는 중"

    # 그리기: 본보기로 새로 그리기, 글로만 그리기, 단계 늘리기
    said = claude("draw", job, ask([{"prompt": "A man on a wet road.", "pics": ["refs/길.png", "out/ref/a-front.png"], "sizes": [0.3, 0.8]}, {"prompt": "An empty wet road."}, {"prompt": "The same road at dawn.", "steps": 30}]))
    got = re.findall(r"^\d\. (.+)$", said, re.M)
    G = SENT[-1]["g"].values()
    scale = sorted(n["inputs"]["megapixels"] for n in G if n["class_type"] == "ImageScaleToTotalPixels")
    text = [n["inputs"].get("prompt") or n["inputs"].get("text") for n in G if "Encode" in n["class_type"] and n["_meta"]["title"] == "지시문"]
    assert len(got) == 3 and all(os.path.exists(p) for p in got) and [("_c%d_" % (i + 1)) in p for i, p in enumerate(got)] == [True] * 3, said
    assert scale == [0.3, 0.8] and sorted((n["inputs"]["steps"], n["inputs"]["cfg"]) for n in G if n["class_type"] == "KSampler") == [(4, 1), (8, 1), (30, 4)], scale      # 첫 그림도 적은 크기로 줄여 넣는다
    assert any(t.startswith("Create a completely new picture") and "wet road. The picture looks like an unretouched still" in t for t in text) and j.view()["steps"][3]["state"] == "run", text

    # 잘못된 부탁은 까닭을 돌려받고, 작업은 이어진다
    assert "작품 폴더 안에 없는" in claude("draw", job, ask([{"prompt": "x", "pics": ["../../settings.json"]}]), ok=False)
    assert "세 장까지" in claude("draw", job, ask([{"prompt": "x", "pics": ["refs/길.png"] * 4}]), ok=False)
    keep, NODES["KSampler"] = NODES["KSampler"], {"input": {"required": {}}, "output": ["LATENT"]}
    assert "모르는 입력" in claude("draw", job, ask([{"prompt": "x"}]), ok=False) and j.state == "run"
    NODES["KSampler"] = keep

    # 고쳐 그리기: 고칠 그림은 나올 크기 그대로 그림 1 로
    new = re.findall(r"^\d\. (.+)$", claude("draw", job, ask([{"prompt": "Change only this: remove the sunglasses.", "fix": got[0]}])), re.M)
    G = SENT[-1]["g"].values()
    assert len(new) == 1 and new[0] not in got and [n["inputs"]["megapixels"] for n in G if n["class_type"] == "ImageScaleToTotalPixels"] == [1.0], new
    assert Image.open(io.BytesIO(UP["%s_s01-ask1-0.png" % pid])).size == (1392, 752) and any("Keep everything else" in str(n["inputs"].get("prompt")) for n in G)

    # 후보 넣기: 노드에 말과 함께 들어가고, 승인은 되지 않는다. 고르는 것은 사용자
    claude("give", job, new[0] + "=가까이서, 찬 빛", got[1] + "=넓게, 사람 없이")
    j = over(job)
    L = looks(pid)
    assert j.state == "done" and [(r["say"], r["by"]) for r in L] == [("가까이서, 찬 빛", "Claude"), ("넓게, 사람 없이", "Claude")] and all(os.path.exists(os.path.join(d, r["file"])) for r in L), L
    st = E.status(pid)["shots"]["s01"]
    assert st["look"] == "없음" and not st["looked"] and "이미 끝났거나" in claude("say", job, "x", ok=False)
    assert S.post("/api/p/%s/look" % pid, {"sid": "s01", "file": L[0]["file"]})["ok"] and E.status(pid)["shots"]["s01"]["look"] == ""
    assert "Claude" not in json.dumps([x for x in E.bridge(pid, "history")["rows"] if x[1] == "승인"], ensure_ascii=False)

    # 다시 부탁하면 앞의 후보를 함께 알려 준다. 앞의 것을 마치고 다시 기다리기까지의 틈에 눌러도 맡겨진다
    r = press(pid)
    assert r["claude"]
    said = heard(ear())
    assert "앞서 그린 후보" in said and "가까이서, 찬 빛" in said and "지금 정한 그림" in said, said

    # 멈추기: 그리는 중에 사용자가 멈추면 GPU 의 작업도 거두고, Claude 는 멈춘 것을 안다
    SLOW["sec"] = 30
    n = len(SENT)
    p = subprocess.Popen([sys.executable, os.path.join(APP, "studio.py"), "draw", r["job"], ask([{"prompt": "x"}])], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    until(lambda: len(SENT) > n and E.Job.every[r["job"]].prompts)
    S.post("/api/p/%s/cancel" % pid, {"job": r["job"]})
    assert over(r["job"]).state == "stop" and "멈춘 부탁" in p.communicate(timeout=20)[0] and SENT[-1]["dead"] and not asks.ASKS


def doors():
    """누가 누른 것을 누가 받는가: Docker 밖의 대화, 손님, 바로 그리기, 두 화면, 닫힌 대화"""
    pid = ready()
    assert E.approve(pid, ["shots"], [], "이대로")["ok"] and E.approve(pid, ["refs"], ["any"], "알아서")["ok"]

    # 웹앱은 Docker 안에, Claude 는 밖에: 같은 작품 폴더를 다른 자리로 본다. 받은 자리로 그림을 열 수 있고, 그 자리로 적어도 웹앱이 알아듣는다
    out = os.path.join(TMP, "바깥")
    subprocess.run(["cmd", "/c", "mklink", "/J", out, E.WORKS], check=True, capture_output=True) if os.name == "nt" else os.symlink(E.WORKS, out)
    os.environ["BLOCKOUT_WORKS"] = out
    try:
        q, slash = ear(), out.replace("\\", "/")
        job, said = press(pid)["job"], heard(q)
        assert slash + "/%s/refs/길.png" % pid in said and E.WORKS.replace("\\", "/") not in said, said
        got = re.findall(r"^\d\. (.+)$", claude("draw", job, ask([{"prompt": "x", "pics": [slash + "/%s/refs/길.png" % pid]}])), re.M)
        assert got[0].startswith(slash) and os.path.exists(got[0]), got
        claude("give", job, got[0] + "=밖에서 넣음")
        assert over(job).state == "done" and looks(pid)[-1]["file"].startswith("out/raw/")
    finally:
        os.environ["BLOCKOUT_WORKS"] = E.WORKS
        os.rmdir(out) if os.name == "nt" else os.remove(out)      # 이은 것만 지운다. 작품은 그대로
    assert os.path.isdir(E.folder(pid))

    # 손님이 누르면 Claude 에게 가지 않고 바로 그린다. 손님은 Claude 의 명령을 부를 수 없다
    q = ear()
    r = press(pid, me={"host": False, "name": "민수", "role": "edit"})
    assert "claude" not in r and over(r["job"]).state == "done" and q.poll() is None and not looks(pid)[-1].get("by"), r
    for me in ({"host": False, "name": "민수", "role": "edit"}, {"host": False, "name": "민수", "role": "view"}):
        try:
            S.post("/api/claude", {"do": "listen"}, me=me)
            raise AssertionError("손님이 부름")
        except S.Host:
            pass
    r = press(pid, quick=True)                                       # 주인이 '바로 그리기'를 골랐을 때
    assert "claude" not in r and over(r["job"]).state == "done" and q.poll() is None

    # 두 화면을 이어 누르면 함께 받는다
    A = [press(pid, x)["job"] for x in ("s01", "s02")]
    said = heard(q)
    while not all(x in said for x in A):                             # 하나를 먼저 받았으면 다시 기다릴 때 나머지가 온다
        said += heard(ear())
    for x in A:
        claude("sorry", x, "시험이라 그리지 않음")
        assert over(x).error == "Claude: 시험이라 그리지 않음"

    # 나를 부른 대화가 닫히면 기다리기도 스스로 끝난다
    q = subprocess.Popen([sys.executable, "-c", "import subprocess, sys, time; print(subprocess.Popen(sys.argv[1:]).pid, flush=True); time.sleep(60)", sys.executable, os.path.join(APP, "studio.py"), "listen"], stdout=subprocess.PIPE, text=True)
    q.stdout.readline()
    asks.NOW["heard"] = 0
    until(lambda: asks.NOW["heard"])
    q.kill()
    nap(2.5)
    asks.NOW["heard"] = 0
    nap(2.5)
    assert not asks.NOW["heard"], "대화가 닫혔는데 계속 기다림"

    # 대화가 닫히면: 전하기 전이면 바로 알리고, 받아 간 뒤에 답이 없으면 정한 시간 뒤에 알린다. 그다음 단추는 바로 그린다
    asks.HEARD, asks.REST, asks.FIRST = 3, 0, 2
    q = ear()
    q.kill()
    q.wait()
    r = press(pid)
    assert r.get("claude") and "대화가 닫혔습니다" in over(r["job"]).error
    q = ear()
    r = press(pid)
    heard(q)
    assert r["claude"] and "답하지 않습니다" in over(r["job"]).error
    until(lambda: not asks.alive())
    r = press(pid)
    assert "claude" not in r and over(r["job"]).state == "done" and len(looks(pid)) == 7, looks(pid)


if __name__ == "__main__":
    try:
        if PART:
            (draws, doors)[PART - 1]()
        else:
            Q = [subprocess.Popen([sys.executable, os.path.abspath(__file__), str(k)]) for k in (1, 2)]
            if any([q.wait() for q in Q]):
                sys.exit("통과하지 못함")
            print("통과: 승인 확인, 맡기기, 그리기, 틀린 부탁, 고쳐 그리기, 후보 넣기, 승인은 사용자만, 멈추기, 손님, 여러 화면, 닫힌 대화, Docker 밖의 대화")
    finally:
        for q in EARS:
            q.kill()
        shutil.rmtree(TMP, ignore_errors=True)
