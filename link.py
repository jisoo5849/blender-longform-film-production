# -*- coding: utf-8 -*-
"""그림과 영상을 만드는 ComfyUI, 글을 쓰는 Ollama 로 가는 길. 주소는 환경 변수 → 내설정.json(설치.cmd 가 적음) → 이 컴퓨터 순서로 고른다.

  ComfyUI(그림·영상)  COMFYUI_URL   없으면 http://127.0.0.1:8188
  Ollama(글·그림 보기)  BLOCKOUT_LLM  없으면 http://127.0.0.1:11434. 꺼져 있으면 ComfyUI 의 작은 모델로 대신한다
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}
BOX = os.environ.get("BLOCKOUT_DOCKER") == "1"                             # Docker 안에서 도는가. 그 안에서는 이 컴퓨터의 창과 폴더를 열 수 없다
MINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "내설정.json")
NOW = {"where": None, "comfy": "http://127.0.0.1:8188", "llm": "", "why": "", "t": 0}
LOCK = threading.Lock()


def kept():
    try:
        with open(MINE, encoding="utf-8") as f:
            return dict(json.load(f))
    except (OSError, ValueError, TypeError):
        return {}


def address(name, word, usual):
    """환경 변수를 빈 글로 두면 쓰지 않는다는 뜻이다"""
    got = os.environ.get(name)
    return (got if got is not None else str(kept().get(word) or usual)).rstrip("/")


def save(comfyui="", ollama=""):
    with open(MINE, "w", encoding="utf-8") as f:
        json.dump({"comfyui": comfyui, "ollama": ollama}, f, ensure_ascii=False, indent=1)


def says(url, timeout=2.5):
    """그 주소가 답하는가"""
    try:
        urllib.request.urlopen(url, timeout=timeout).read(200)
        return True
    except urllib.error.HTTPError as e:
        return e.code < 500
    except (OSError, ValueError):
        return False


NOW["comfy"] = address("COMFYUI_URL", "comfyui", NOW["comfy"]) or NOW["comfy"]


def connect(force=False):
    """주소를 읽고 NOW 를 채운다"""
    with LOCK:
        if not force and NOW["where"] and time.time() - NOW["t"] < 20:
            return NOW
        comfy = address("COMFYUI_URL", "comfyui", "http://127.0.0.1:8188") or "http://127.0.0.1:8188"
        llm = address("BLOCKOUT_LLM", "ollama", "http://127.0.0.1:11434")
        good = says(comfy + "/system_stats")
        NOW.update(where="own" if good else None, comfy=comfy, llm=llm if llm and says(llm + "/api/version") else "", t=time.time(),
                   why="" if good else "ComfyUI(%s)에 닿지 않습니다. ComfyUI 를 켜거나, 다른 주소면 설치.cmd 를 다시 눌러 주소를 적어 주세요." % comfy)
        return NOW


def models():
    """글 모델 목록"""
    try:
        with urllib.request.urlopen(NOW["llm"] + "/api/tags", timeout=6) as r:
            return [m["name"] for m in json.loads(r.read())["models"]]
    except (OSError, ValueError, KeyError):
        return []
