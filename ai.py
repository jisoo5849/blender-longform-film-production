# -*- coding: utf-8 -*-
"""AI 도우미: 샷 표 초안, 한국어 부탁을 그림 모델의 말로 옮기기, 레퍼런스와 결과 그림 보기. GPU 서버의 모델만 쓴다.
글은 Qwen3.8 27B, 그림 보기는 Qwen3-VL 32B(서버의 Ollama). 닿지 않으면 ComfyUI 의 작은 모델(Qwen3.5 9B · Gemma4 E4B)로 대신한다.
Claude 구독이나 외부 서비스는 쓰지 않는다. 틀릴 수 있어, 돌려준 것은 언제나 사용자가 고칠 수 있는 초안이다."""
import base64
import difflib
import json
import math
import os
import re
import subprocess
import time
import uuid

import engine
import link
import plans
from plans import number, text as tidy

BIG = {"글": ("qwen3.8:27b", "qwen3.5:9b"), "그림": ("qwen3-vl:32b-instruct", "qwen3-vl:8b-instruct")}      # 서버의 Ollama 에서 앞에 있는 것부터
USED = {}                                                                # 마지막에 쓴 모델(화면에 보여 준다)
WRITER = ("qwen3.5_9b_w4a8_gptq.safetensors", "qwen_image")               # 글(약 10초)
EYES = ("gemma4_e4b_it_fp8_scaled.safetensors", "ltxv")                    # 그림 보기(약 10초)
SIZES, SET = plans.SIZES, {k: v for k, v in plans.THINGS.items() if k not in ("cyl", "ball")}


def shrink(path, most=1280):
    """그림을 작게 줄여 base64 로"""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", "scale='min(%d,iw)':-2" % most, "-frames:v", "1", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"], capture_output=True, check=True, **engine.HIDE)
    return base64.b64encode(r.stdout).decode()


def ask(prompt, system, image=None, length=1600, seed=7, heat=0.5, shape=None, big=False):
    """한 번 묻고 답을 글로 받는다. image = 그림 파일(여러 장이면 목록). shape = 답의 꼴(JSON 스키마). 큰 모델이 닿지 않으면 작은 모델로"""
    pics = [image] if isinstance(image, str) else list(image or [])
    kind = "그림" if pics else "글"
    if link.NOW["llm"]:
        have = link.models()
        name = next((m for m in BIG[kind] if m in have), None)
        if name:
            m = {"role": "user", "content": prompt, **({"images": [shrink(p) for p in pics]} if pics else {})}
            b = {"model": name, "stream": False, "messages": [{"role": "system", "content": system}, m], "options": {"num_predict": length, "temperature": heat, "seed": seed, "num_ctx": 16384}, **({"format": shape} if shape else {}), **({} if "vl" in name else {"think": False})}
            try:
                q = engine.urllib.request.Request(link.NOW["llm"] + "/api/chat", data=json.dumps(b).encode(), headers={"Content-Type": "application/json"})
                with engine.urllib.request.urlopen(q, timeout=900) as r:
                    out = json.loads(r.read())["message"]["content"]
                if out.strip():
                    USED[kind] = name
                    return out
            except (OSError, ValueError, KeyError):
                pass                                                # 작은 모델로 이어 간다
    if big:                                                         # 큰 모델이 아니면 맡기지 않는 일(사진 살펴보기)
        raise RuntimeError("GPU 서버의 큰 모델에 닿지 않습니다")
    return small(prompt, system, pics[0] if pics else None, length, seed, heat)


def small(prompt, system, image=None, length=1600, seed=7, heat=0.5):
    """ComfyUI 안의 작은 글·그림 모델로 묻는다. image = 서버에 올릴 그림 파일"""
    clip, kind = EYES if image else WRITER
    USED["그림" if image else "글"] = clip.split("_")[0] + " " + clip.split("_")[1]
    g = {"1": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": kind, "device": "default"}, "_meta": {"title": "글 모델"}},
         "2": {"class_type": "TextGenerate", "inputs": {"clip": ["1", 0], "prompt": prompt, "max_length": length, "sampling_mode": "on", "sampling_mode.temperature": heat, "sampling_mode.top_k": 40, "sampling_mode.top_p": 0.9,
                                                        "sampling_mode.min_p": 0.05, "sampling_mode.repetition_penalty": 1.05, "sampling_mode.seed": seed, "thinking": False, "use_default_template": True, "system_prompt": system}, "_meta": {"title": "답 쓰기"}},
         "3": {"class_type": "PreviewAny", "inputs": {"source": ["2", 0]}, "_meta": {"title": "답"}}}
    if image:
        g["4"] = {"class_type": "LoadImage", "inputs": {"image": upload(image)}, "_meta": {"title": "볼 그림"}}
        g["2"]["inputs"]["image"] = ["4", 0]
    pid, t = engine.comfy("/prompt", {"prompt": g, "client_id": "blockout-ai"}, 60)["prompt_id"], time.time()
    while time.time() - t < 240:
        time.sleep(0.8)
        h = engine.comfy("/history/" + pid, timeout=30).get(pid)
        s = (h or {}).get("status") or {}
        if h and (h.get("outputs") or s.get("status_str") == "error"):
            for o in (h.get("outputs") or {}).values():
                if o.get("text"):
                    return "".join(o["text"])
            raise RuntimeError("글 모델이 답을 쓰지 못했습니다: " + "; ".join(str(m[1].get("exception_message", ""))[:200] for m in s.get("messages") or [] if m[0] == "execution_error"))
    raise RuntimeError("글 모델이 4분 안에 답하지 않았습니다. 앞에 긴 작업이 있는지 보세요")


def upload(path):
    """그림을 서버의 내 입력 폴더에 올린다(긴 쪽 1024 로 줄여서)"""
    name = "blockout_look_%s.png" % uuid.uuid4().hex[:8]
    small = os.path.join(engine.WORKS, ".tmp")
    os.makedirs(small, exist_ok=True)
    p = os.path.join(small, name)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vf", "scale='if(gt(iw,ih),min(1024,iw),-2)':'if(gt(iw,ih),-2,min(1024,ih))'", "-frames:v", "1", p], check=True, **engine.HIDE)
    b, data = uuid.uuid4().hex, open(p, "rb").read()
    body = ("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\nContent-Type: image/png\r\n\r\n" % (b, name)).encode() + data + ("\r\n--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--%s--\r\n" % (b, b)).encode()
    q = engine.urllib.request.Request(engine.base() + "/upload/image", data=body, headers={"Content-Type": "multipart/form-data; boundary=" + b})
    with engine.urllib.request.urlopen(q, timeout=60) as r:
        name = json.loads(r.read())["name"]
    os.remove(p)
    return name


def pick_json(text):
    """답에서 JSON 하나를 꺼낸다. 앞뒤에 붙은 말과 흔한 어긋남(끝 쉼표)은 고쳐 읽는다"""
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise ValueError("답이 정해진 꼴이 아닙니다")
    s = text[a:b + 1]
    for t in (s, re.sub(r",\s*([}\]])", r"\1", s)):
        try:
            return json.loads(t)
        except ValueError:
            pass
    raise ValueError("답이 정해진 꼴이 아닙니다")


DIRECTOR = ("You are an experienced film director and cinematographer. You break a story into shots for a Blender blockout that will be turned into live-action footage. Every shot shows one clear event, has a reason, and the shots build on each other: "
            "set up the place, build tension, land the decisive moment, show its consequence on a face. Write natural Korean in the fields marked Korean, English in the fields marked English. Answer with one JSON object only.")
MOVE = ("still", "push in", "pull out", "orbit left", "orbit right", "follow", "crane up", "handheld")
DO = ("stand", "sit", "talk", "walk", "turn", "hit", "motion")
_t, _n = {"type": "string"}, {"type": "number"}
_one = lambda *x: {"type": "string", "enum": list(x)}  # noqa: E731
SHAPE = {"type": "object", "required": ["people", "shots"], "properties": {
    "people": {"type": "array", "items": {"type": "object", "required": ["id", "name", "word", "sex", "height", "look"], "properties": {"id": _t, "name": _t, "word": _t, "sex": _one("m", "f"), "height": _n, "look": _t}}},
    "shots": {"type": "array", "items": {"type": "object", "required": ["see", "know", "feel", "why", "who", "size", "side", "height", "move", "place", "light", "pose", "act", "sound", "stand", "doing", "set"], "properties": {
        **{k: _t for k in ("see", "know", "feel", "why", "place", "light", "pose", "act", "sound")}, "who": {"type": "array", "items": _t}, "size": _one(*SIZES), "side": _n, "height": _one("low", "eye", "high"), "move": _one(*MOVE),
        "stand": _one("alone", "facing each other", "side by side", "one behind the other"),
        "doing": {"type": "array", "items": {"type": "object", "required": ["who", "do"], "properties": {"who": _t, "do": _one(*DO), "motion": _t}}}, "set": {"type": "array", "items": _t}}}}}}


def plan(story, secs, people, look, note=""):
    """시나리오 → 인물과 샷 표 초안. secs = 화면마다의 초(사용자가 정한 대로). 화면이 많으면 여섯 개씩 나눠 쓰고, 앞에 쓴 것을 보여 주며 이어 간다"""
    P, S, d = [dict(p) for p in people], [], {}
    for at in range(0, len(secs), 6):
        part = secs[at:at + 6]
        cast = "\n".join("- id %s: %s, %s, %s" % (p.get("old") or p["id"], p.get("name", ""), p.get("word", ""), p.get("look", "")) for p in P)
        text = """Story (Korean, written by the user, do not change it):
%s
%s
The film has %d shots. Write shots %d to %d now, %s seconds long. %s
%s
Fields of a shot:
- see (Korean): what the audience sees, one sentence. know (Korean): what they understand from it. feel (Korean): two or three words. why (Korean): why this size, angle and movement.
- who: ids of the people visible. size: close (only the face) | chest | medium (waist up) | full (head to shoes) | wide (the place is large).
- side: camera angle in degrees seen from the first person: 0 = in front of the face, 90 = that person's left side, -90 = right side, 180 = behind. height: low | eye | high.
- move: %s. "follow" keeps a walking person in frame.
- place (English): only what is visible in this shot, materials, weather, what stands where. light (English): where the light comes from, colour. pose (English): body pose and facial expression of each visible person as "id: words", separated by semicolons, e.g. "a: both fists clenched, jaw tight; b: chin up"; when an expression changes during the shot write "at the start -> at the end". Never write where a head is turned. Anger is "jaw clenched, brows drawn together"; never write "teeth bared", it becomes a grin. act (English): what happens during the shot, one or two sentences. sound (English): sounds that are heard.
- stand: how the people stand to each other. doing: for each visible person {"who": id, "do": one of %s, "motion": 1-3 English words to search a motion-capture library, only when do is "motion"}.
  walk = walks forward. turn = slowly turns the head toward the other person or the camera. hit = is struck by another person in the same shot who does a punch or a push. motion = anything that needs a real recorded movement, e.g. cross punch, picking up, sitting down. Movements we already have, use these exact names when they fit: %s.
- set: 0 to 4 large objects of the place in the background, each as object + behind or far behind + left, center or right; the object is one of: %s.
Rules: a person's word is a plain noun that fits the sex (man, young man, woman, old man, boy), never a role such as attacker; two people get different words. In act and pose call people by that word. When two people fight, touch, meet or talk, show both of them in a medium, full or wide shot; a close or chest shot shows one person. The first shot of a place is wide or full. Change the size or the angle from shot to shot. Keep the camera on the same side of two people facing each other. Repeat the same place words for the same place. In a fight write "both fists clenched" in pose and "a clenched fist" in act. Do not describe anything a camera cannot see.""" % (
            story.strip()[:6000], "The user also asked: " + note if note else "", len(secs), at + 1, at + len(part), ", ".join("%g" % x for x in part),
            "Already written:\n" + "\n".join("%d. %s (%s, %s)" % (k + 1, x.get("see"), x.get("size"), x.get("place", "")[:90]) for k, x in enumerate(S)) if S else "",
            "Use exactly these people and ids:\n" + cast if P else 'people: invent the fewest people the story needs: id a, b, c…; name (Korean): 짧은 이름표; word (English); sex m or f; height in metres; look (English): starts with "a Korean man of about 35", then hair, face, clothes from top to shoes.', ", ".join(MOVE), ", ".join(DO), ", ".join(engine.library()) or "none", ", ".join(SET))
        err = None
        for seed in (7, 21, 77):
            try:
                d = pick_json(ask(text, DIRECTOR, seed=seed, length=900 + 520 * len(part), shape=SHAPE))
                got = [s for s in d.get("shots", []) if isinstance(s, dict)][:len(part)]
                if len(got) < len(part):
                    raise ValueError("화면이 %d개만 나왔습니다" % len(got))
                break
            except ValueError as e:
                err = e
        else:
            raise RuntimeError("초안을 쓰지 못했습니다(%s). 한 번 더 누르거나 직접 적어 주세요" % err)
        if not P:
            P = [{"id": "abcdefgh"[i], "old": str(p.get("id", "")), "name": tidy(p.get("name"), 20) or "인물 %d" % (i + 1), "word": tidy(p.get("word"), 30) or "person", "sex": "f" if str(p.get("sex", "")).lower().startswith("f") else "m",
                  "height": number(p.get("height"), 1.7, 0.6, 2.2), "body": "child" if number(p.get("height"), 1.7, 0.6, 2.2) < 1.45 else "adult", "look": tidy(p.get("look"))} for i, p in enumerate(d.get("people", [])[:8]) if isinstance(p, dict)]
        S += got
    ids = {p.get("old") or p["id"]: p["id"] for p in P}
    out, seen = [], []
    for i, (s, sec) in enumerate(zip(S, secs)):
        q = engine.new_shot(i, sec)
        q.update({k: tidy(s.get(k), 700) for k in ("see", "know", "feel", "why", "place", "light", "pose", "act", "sound")})
        q["who"] = [ids[w] for w in map(str, s.get("who") or []) if w in ids]
        size, move = str(s.get("size", "")).strip().lower(), str(s.get("move", "")).lower()
        q["camera"] = {"size": size if size in SIZES else "medium", "side": round(number(s.get("side"), -30, -180, 180) / 5) * 5, **{"low": {"up": -0.6}, "high": {"up": 0.9}}.get(str(s.get("height", "")).lower(), {})}
        q["camera"].update(next((v for k, v in {"push": {"push": 0.5 if size in ("close", "chest") else 0.9}, "pull": {"push": -0.8}, "orbit l": {"orbit": -24}, "orbit r": {"orbit": 24}, "follow": {"follow": True}, "crane": {"rise": 1.6, "push": -0.8}, "hand": {"shake": 0.5}}.items() if k in move), {}))
        q["doing"] = {ids.get(str(x.get("who"))): x for x in s.get("doing") or [] if isinstance(x, dict) and str(x.get("who")) in ids}
        struck = [w for w in q["who"] if (q["doing"].get(w) or {}).get("do") == "hit"]
        if struck:                                                  # 맞는 사람이 있으면 때리는 사람은 동작 파일로 움직인다. 둘 다 '맞음'으로 적는 일이 있다
            if len(struck) == len(q["who"]) and len(struck) > 1:
                struck = struck[1:]
            for w in q["who"]:
                if w not in struck and (q["doing"].get(w) or {}).get("do") != "motion":
                    q["doing"][w] = {"do": "motion", "motion": "cross punch"}
            if len(q["who"]) > 1 and q["camera"]["size"] in ("close", "chest", "medium"):      # 허리 위로 잡으면 뻗은 팔과 밀려나는 몸이 화면 밖으로 나간다. 온몸으로 잡고 다가간다
                q["camera"].update(size="full", push=q["camera"].get("push") or 0.6)
        q["stage"] = spots(q, s, ids, seen)
        q.pop("doing")
        out.append(q)
    for p in P:
        p.pop("old", None)
    return {"people": P, "shots": out, "dress": True, "model": USED.get("글", "")}


def spots(q, s, ids, seen):
    """말로 적은 자리와 동작과 물건 → BLOCKOUT 의 무대. 같은 장소의 화면은 물건과 사람 자리를 이어받는다(seen = 앞 화면들의 (장소, 무대))"""
    who, how, r5, doing = q["who"], str(s.get("stand", "")).lower(), lambda v: round(v * 20) / 20, q["doing"]
    old = next((st for place, st in reversed(seen) if difflib.SequenceMatcher(None, place, q["place"].lower()).ratio() > 0.55), None)
    was, M, end = {p["who"]: p for p in (old or {}).get("people", [])}, [], {}
    fight = any(x.get("do") == "hit" for x in doing.values())
    for i, w in enumerate(who):
        near = 0.5 if fight else 0.62
        x, y, yaw = (i - (len(who) - 1) / 2) * 1.2, 0, 0
        if len(who) > 1 and "fac" in how or fight:
            x, y, yaw = (-near, near)[i % 2], i // 2 * 0.8, (90, -90)[i % 2]
        elif len(who) > 1 and "behind" in how:
            x, y = 0.3 * i, 1.1 * i
        do = str((doing.get(w) or {}).get("do", "auto"))
        go, on = 2 if do == "walk" else 0, all(k in was for k in who) and not fight
        if on:
            x, y, yaw = (was[w][k] for k in ("x", "y", "yaw"))
        s1, c1, back = math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0 if on else go / (2 if len(who) < 2 else 1)      # 처음 나오는 사람은 걸어 들어와 그 자리에 선다
        x, y = x - s1 * back, y + c1 * back
        m = dict({"who": w, "x": r5(x), "y": r5(y), "yaw": yaw, "do": do if do in ("sit", "walk", "talk", "turn", "hit", "stand", "motion") else "auto"}, **({"go": go} if go else {}))
        if do == "motion":
            m["motion"] = tidy(doing[w].get("motion"), 40) or "idle"
        if len(who) > 1 and m["do"] in ("stand", "talk", "turn", "hit", "auto"):
            m["lookat"] = next(k for k in who if k != w)
        M.append(m)
        end[w] = dict(m, x=r5(x + s1 * go), y=r5(y - c1 * go))
    T = [dict(t) for t in (old or {}).get("things", [])]
    c = q["camera"]
    if M and abs(M[0]["yaw"]) == 90:                                  # 마주 선 두 사람은 언제나 같은 쪽에서 본다(좌우가 뒤바뀌지 않게). 둘 다 보이면 옆에서
        c["side"] = -int(math.copysign(1, M[0]["yaw"])) * round(min(115, max(65, abs(c["side"]))) if len(M) > 1 else min(150, max(20, abs(c["side"]))))
    if old is None:
        t = math.radians((M[0]["yaw"] if M else 0) + q["camera"]["side"])        # 카메라가 보는 쪽이 뒤, 그 오른쪽이 오른쪽
        used = {}
        for line in [str(x).lower() for x in s.get("set") or [] if isinstance(x, str)][:4]:
            k = next((k for k in SET if k in line), None)
            if not k:
                continue
            (w, d, h), far = SET[k], 7 if "far" in line else 3.6
            side = -1 if "left" in line else 1 if "right" in line else 0
            go = side * (2.4 if far < 5 else 4) + (used.get((side, far), 0) * 2.2) * (side or 1)
            used[side, far] = used.get((side, far), 0) + 1
            T.append({"id": "t%d" % (len(T) + 1), "kind": k, "x": r5(math.cos(t) * go - math.sin(t) * far), "y": r5(math.sin(t) * go + math.cos(t) * far), "z": 0, "w": w, "d": d, "h": h,
                      "yaw": round((math.degrees(t) + (90 if k == "car" else 0) + 180) % 360 - 180)})
    for p in M:
        mine = next((t for t in T if t.get("of") == p["who"]), None)
        if p["do"] == "sit" and mine is None:                        # 앉은 사람에게는 의자를. 자리가 바뀌면 의자도 따라간다
            T.append(mine := {"id": "t%d" % (len(T) + 1), "kind": "chair", "of": p["who"], "z": 0, "w": 0.5, "d": 0.5, "h": 0.9})
        if p["do"] == "sit":
            mine.update(x=p["x"], y=p["y"], yaw=p["yaw"])
    stage = {"people": M, "things": T}
    seen.append((q["place"].lower(), {"people": list({**was, **end}.values()), "things": T}))
    return stage


_side = "side = where the camera stands around the person in degrees: 0 in front of the face, 90 at that person's left side, -90 at the right side, 180 behind; 40 is a normal three-quarter view"
SAY = {  # 레퍼런스 노드에 우리말로 적은 부탁 → 모델과 Blender 가 쓰는 값
    "motion": ("""A film director describes in Korean how a person moves: "%s"
Return JSON. text (English): the body movement and pose for a picture model, 10 to 25 words, no names, no camera. search (English): 1 to 3 words to find this movement in the Mixamo library, e.g. cross punch, sad walk, picking up. ko (Korean): 이해한 것을 한 문장으로.""",
               {"type": "object", "required": ["text", "search", "ko"], "properties": {"text": _t, "search": _t, "ko": _t}}),
    "face": ("""A film director describes a facial expression in Korean: "%s"
Return JSON. text (English): eyebrows, eyes, mouth and gaze for a picture model, 8 to 18 words, no names. ko (Korean): 이해한 것을 한 문장으로.""", {"type": "object", "required": ["text", "ko"], "properties": {"text": _t, "ko": _t}}),
    "place": ("""A film director describes a place in Korean: "%s"
Return JSON. text (English): the place, materials, weather, time of day and what stands where for a picture model, 20 to 45 words, no people. light (English): where the light comes from and its colour, 8 to 20 words. ko (Korean): 이해한 것을 한 문장으로.""", {"type": "object", "required": ["text", "light", "ko"], "properties": {"text": _t, "light": _t, "ko": _t}}),
    "camera": ("""A film director describes in Korean how the camera should film a person: "%s"
Return JSON for a 3D camera. Fill only what the director says or clearly means; use null for the rest.
size: close = only the face | chest | medium = waist up | full = whole body | wide = the place is large. """ + _side + """. up = height above (+) or below (-) the eyes in metres, e.g. low angle -0.8, high angle 1.2, bird's eye 5. lens in mm: wide 20-28, normal 35-50, tele 85.
Movement during the shot, null when still: push = metres forward (negative = back away), slide = metres to the right (negative = left), rise = metres up, orbit = degrees around the person, shake = 0 to 2 handheld, lens2 = lens at the end of a zoom, follow = true when the camera travels with a walking person.
ko (Korean): 이해한 것을 한 문장으로.""", {"type": "object", "required": ["ko"], "properties": {"size": {"type": ["string", "null"], "enum": [*SIZES, None]}, **{k: {"type": ["number", "null"]} for k in ("side", "up", "lens", "push", "slide", "rise", "orbit", "shake", "lens2")}, "follow": {"type": ["boolean", "null"]}, "ko": _t}}),
}


def say(kind, words):
    """우리말 부탁을 읽어 칸에 넣을 값으로 → {text, light, search, shelf, camera, ko, model}"""
    q, shape = SAY[kind]
    q, have = q % words.replace('"', "'"), engine.library()
    if kind == "motion" and have:                                   # 이름이 조금 달라도 찾게, 보관함의 목록을 보여 주고 고르게 한다
        q += "\nshelf: recorded movements we already have: %s. If one of them clearly is this movement, its exact name, otherwise an empty string." % ", ".join(have)
        shape = dict(shape, required=[*shape["required"], "shelf"], properties=dict(shape["properties"], shelf={"type": "string", "enum": [*have, ""]}))
    for seed in (7, 21):
        try:
            d = pick_json(ask(q, "You turn a Korean film director's words into exact values. Fields marked Korean are written in Korean (한국어). Answer with one JSON object only.", length=500, seed=seed, heat=0.2, shape=shape))
            break
        except ValueError:
            d = None
    if d is None:
        raise RuntimeError("부탁을 읽지 못했습니다. 조금 바꿔 다시 적어 주세요")
    out = {k: tidy(d.get(k)) for k in ("text", "light", "ko", "search") if d.get(k)}
    if kind == "motion":
        out["shelf"] = d["shelf"] if d.get("shelf") in have else plans.shelf(out.get("search", ""))
    if kind == "camera":
        c = {k: number(d[k], None, *lo) for k, lo in {"side": (-180, 180), "up": (-3, 30), "lens": (14, 200), **plans.MOVES}.items() if d.get(k) is not None}
        out["camera"] = {**({"size": d["size"]} if d.get("size") in SIZES else {}), **{k: round(v, 2) for k, v in c.items() if v is not None and (v or k == "side")}, **({"follow": True} if d.get("follow") else {})}
    out["model"] = USED.get("글", "")
    return out


READ = {
    "camera": ("""Look at the picture as a cinematographer. Ignore who the people are. Return this JSON:
{"size":"close | chest | medium | full | wide","seen":"front | three-quarter | profile | back","facing":"left | right | camera","height":"low | eye | high","lens":35,"text":"Korean: 구도를 한 문장으로"}
size: close = the face fills the picture, chest = head to chest, medium = head to waist, full = the whole body from head to feet, wide = the place is large and people are small. seen: which side of the main person's body and face we see; profile = only one eye or one side of the face is visible. facing: toward which edge of the picture the main person looks. height: camera height compared to the eyes. lens: focal length guess, 18 to 100.""", 240),
    "place": ("""Describe only the place in this picture for a film set, not the people. Return this JSON:
{"text":"English: the place, materials, weather, time of day, what stands where, 25-45 words","light":"English: light sources, direction, colour, 10-20 words","ko":"Korean: 장소를 한 문장으로"}""", 320),
    "face": ("""Describe only the facial expression and the direction of the gaze in this picture, not the identity, age, hair or clothes. Return this JSON:
{"text":"English: eyebrows, eyes, mouth and gaze, 8-18 words","ko":"Korean: 표정을 한 문장으로"}""", 220),
    "motion": ("""Describe only the body pose or movement of the main person in this picture, not the identity or clothes. Return this JSON:
{"text":"English: what the arms, legs, torso and head do, 12-25 words","search":"English: 1-3 words to search a motion-capture library, e.g. cross punch","ko":"Korean: 동작을 한 문장으로"}""", 260),
    "sheet": ("""Describe the person in this character sheet so that an artist can draw the same person again. Return this JSON:
{"word":"English noun, e.g. young woman","sex":"m or f","look":"English: age, hair, face, clothes from top to shoes, 25-45 words","ko":"Korean: 한 문장으로"}""", 320),
}


def read(kind, path):
    """레퍼런스 그림(영상이면 뽑은 장면)을 읽어 칸에 넣을 글로"""
    text, n = READ[kind]
    for seed in (7, 21):
        try:
            d = pick_json(ask(text, "You describe pictures precisely for a film crew. Fields marked Korean are written in Korean (한국어). Answer with one JSON object only. No markdown.", image=path, length=n, seed=seed, heat=0.3))
            break
        except ValueError:
            d = None
    if d is None:
        raise RuntimeError("그림을 읽지 못했습니다. 직접 적어 주세요")
    out = {k: tidy(d.get(k)) for k in ("text", "light", "ko", "search", "word", "look") if d.get(k)}
    if kind == "camera":
        size = str(d.get("size", "")).lower().strip()
        seen, to = str(d.get("seen", "")).lower(), str(d.get("facing", "")).lower()
        turn = 0 if "front" in seen else 180 if "back" in seen else 90 if "profile" in seen else 40
        out["camera"] = {"size": size if size in SIZES else "medium", "side": turn if "left" in to or turn in (0, 180) else -turn, "lens": round(number(d.get("lens"), 0, 18, 100))}      # 화면 오른쪽을 보면 그 사람의 오른쪽에서 찍은 것
        out["camera"].update({"low": {"up": -0.7}, "high": {"up": 0.9}}.get(str(d.get("height", "")).lower().strip(), {}))
    if kind == "sheet":
        out["sex"] = "f" if str(d.get("sex", "")).lower().startswith("f") else "m"
    return out
