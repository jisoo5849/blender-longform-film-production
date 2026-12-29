# -*- coding: utf-8 -*-
"""설치 시험. 진짜 ComfyUI 와 winget 을 쓰지 않는다.   python tests/test_setup.py"""
import http.server
import importlib.util
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for k in ("COMFYUI_URL", "BLOCKOUT_LLM"):
    os.environ.pop(k, None)
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("setup_", os.path.join(HERE, "설치.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
S.link.MINE = os.path.join(tempfile.mkdtemp(prefix="blockout-setup-"), "내설정.json")      # 진짜 설정을 건드리지 않게


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        good = self.path in ("/system_stats", "/api/version", "/api/tags")
        body = b'{"system": {"comfyui_version": "0"}, "models": [{"name": "m"}]}'
        self.send_response(200 if good else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
fake, said = "127.0.0.1:%d" % s.server_address[1], []
S.say = lambda t="": said.append(t)


def answers(*a):
    left = list(a)
    return lambda q="": left.pop(0)


assert S.tidy(" " + fake + "/ ") == "http://" + fake and S.tidy("https://a.example:1/") == "https://a.example:1" and S.tidy("") == ""
S.input = answers("127.0.0.1:9", fake, fake)                       # 닿지 않는 주소 → 맞는 주소 → Ollama
assert S.where() and S.link.kept() == {"comfyui": "http://" + fake, "ollama": "http://" + fake}
assert any("닿지 않습니다" in t for t in said)
n = S.link.connect(force=True)
assert n["where"] == "own" and n["comfy"] == n["llm"] == "http://" + fake and S.link.models() == ["m"] and not n["why"]
S.link.save("http://127.0.0.1:9", "http://127.0.0.1:9")
n = S.link.connect(force=True)
assert n["where"] is None and "설치.cmd" in n["why"] and n["llm"] == ""
os.environ["COMFYUI_URL"] = "http://" + fake                       # 환경 변수가 먼저다
assert S.link.connect(force=True)["where"] == "own"
print("통과: 주소 다듬기, ComfyUI 와 Ollama 찾기, 닿지 않을 때, 환경 변수")
