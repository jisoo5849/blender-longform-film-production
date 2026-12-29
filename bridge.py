# -*- coding: utf-8 -*-
"""작품 폴더의 tools/film.py 를 불러 답을 JSON 한 줄(@@…)로 돌려준다. 웹앱의 뒤편(engine.py)이 부른다.
  python bridge.py <작품 폴더> <할 일>      값은 표준 입력으로 JSON
막는 규칙은 film.py 것을 그대로 쓴다. 여기서 바꾸는 것은 하나뿐이다: film.py 는 그린 지 20초가 안 된 블록아웃의 승인을 받지 않는데(AI 가 대신 적는 것을 막으려고), 웹앱에서는 사람이 화면을 보고 직접 누르므로 2초로 줄인다."""
import contextlib
import io
import json
import os
import sys

ROOT, WHAT = os.path.abspath(sys.argv[1]), sys.argv[2]
K = json.loads(sys.stdin.read() or "{}")
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
import film  # noqa: E402

film.SEE = 2
for sid_, card_ in (K.get("models") or {}).items():                  # BLOCKOUT 을 따라가지 않는 모델을 고른 화면은 끝 사진도 있어야 한다
    if sid_ in film.SHOT and card_ in film.CARDS:
        film.SHOT[sid_]["model"] = card_


def quiet(fn, *a, **k):
    """부르고, 화면에 나온 글과 멈춘 까닭을 돌려준다"""
    out, why = io.StringIO(), ""
    with contextlib.redirect_stdout(out):
        try:
            fn(*a, **k)
        except SystemExit as e:
            why = str(e.code)
        except OSError as e:                                        # GPU 서버에 닿지 않음
            why = str(e)
    return out.getvalue(), why


def status():
    """화면마다 어디까지 왔는가"""
    past = (film.rows("records.jsonl") or [{}])[-1]
    facts = film.facts() if os.path.exists(os.path.join(film.GUIDE, "facts.json")) else {}
    was = {}
    for y in film.rows("steps.jsonl"):
        was.update(y.get("was", {}) if y["do"] == "approve" and y["what"] == "shots" else {})
    S = {}
    for i, s in film.SHOT.items():
        now = film.shown(i)[:4]                                     # 길이·보이는 것·알게 되는 것·느낌. 카메라는 BLOCKOUT 에서 정하므로 견주지 않는다
        P = {t: film.ok("%s_%s" % (i, t)) for t in film.tags(i)}
        made = os.path.join(film.OUT, "preview", i + ".mp4")
        S[i] = {"shots": film.asked("shots", i) or ("바뀜" if i in was and was[i][:4] != now else ""), "refs": film.asked("refs", i), "look": film.asked("look", i), "block": film.asked("block", i), "gpu": film.asked("gpu", i), "pics": film.asked("pics", i),
                "lack": film.lack_of(i), "looked": os.path.exists(film.look(i)), "photos": {k: "out/ok/%s_%s.png" % (i, k) if os.path.exists(p) else "" for k, p in P.items()},
                "built": os.path.exists(made) and i in facts, "bad": [b for b in facts.get(i, {}).get("bad", []) if "cast 에 없는" not in b],      # 나오는 사람은 웹앱이 채우므로 그 알림은 뺀다
                "camera": facts.get(i, {}).get("camera", ""), "stale": os.path.exists(made) and i not in K["fresh"],
                "blocks": ["out/guide/%s_%s_block.png" % (i, t) for t in film.tags(i, True) if os.path.exists(film.guide(i, t, "block"))], "preview": "out/preview/%s.mp4" % i if os.path.exists(made) else "",
                "clip": "out/ok/%s.mp4" % i if os.path.exists(os.path.join(film.OK, i + ".mp4")) else ""}
    done = film.stamp()
    fresh = done and all(S[i]["clip"] for i in S) and not any(os.path.getmtime(os.path.join(film.OK, i + ".mp4")) > os.path.getmtime(os.path.join(film.OUT, "film.mp4")) for i in S)
    mine = past if past.get("완성본", {}).get("때") == done else {}
    return {"story": bool(film.story()), "shots": S, "film": "out/film.mp4" if done else "", "fresh": bool(fresh), "review": mine.get("최종 검수", {}), "next": mine.get("다음에 바꿀 것", []), "round": mine.get("판", 0)}


def history():
    """기록 창: 승인, 만든 것, 고른 것, 최종 검수"""
    name = {k: v[0] for k, v in film.ASK.items()}
    out = []
    for x in film.rows("steps.jsonl"):
        d = x["do"]
        if d == "approve":
            out.append([x["time"], "승인", "%s %s" % (name.get(x["what"], x["what"]), " ".join(q for q in x["on"] if q != "*")), x["said"]])
        elif d == "make":
            out.append([x["time"], "만들기", x["job"], ", ".join(q["out"] for q in x["items"])[:160]])
        elif d in ("pick", "take"):
            out.append([x["time"], "고름", x["name"], x.get("file", "") + (" · " + " / ".join(x["bad"]) if x.get("bad") else "")])
        elif d == "bring":
            out.append([x["time"], "레퍼런스", " ".join(x["on"]), json.dumps(x["what"], ensure_ascii=False)[:160]])
        elif d == "join":
            out.append([x["time"], "잇기", " ".join(x["shots"]), " / ".join(x.get("bad") or []) or "이상 없음"])
    for r in film.rows("records.jsonl"):
        for k, v in r.get("최종 검수", {}).items():
            if v:
                out.append([r["날짜"], "최종 검수", "%d판 %s" % (r["판"], k), " / ".join(v)])
        if r.get("다음에 바꿀 것"):
            out.append([r["날짜"], "다음에", "%d판" % r["판"], " / ".join(r["다음에 바꿀 것"])])
    return {"rows": out}


class Tuned:
    """도구의 그림 작업을 조금 다르게 짠다. first = 첫 그림도 적은 크기(백만 화소)로 줄여 넣기: 도구는 첫 그림을 언제나 나올 크기로 넣어서, 본보기로만 줄 때에도 그 그림의 구도를 베낀다. steps = 빠른 판을 빼고 그만큼의 단계로"""

    def __init__(self, F, first=0, steps=0):
        self.F, self.first, self.steps, self.save = F, first, steps, F.save

    def __call__(self, kind, title, **inp):
        if self.steps and kind == "LoraLoaderModelOnly":
            return inp["model"][0]
        if self.steps and kind == "KSampler":
            inp.update(steps=self.steps, cfg=4)
        if self.first and title == "참고 크기 1":
            inp["megapixels"] = self.first
        return self.F(kind, title, **inp)


film.comfy.KINDS.update(paint=lambda F, first, **k: film.comfy.edit(Tuned(F, first), **k), full=lambda F, steps, **k: film.comfy.t2i(Tuned(F, 0, steps), **k))


def draw(sid, items, seed):
    """Claude 가 쓴 글대로 기준 이미지를 그릴 작업(asks.py). 고칠 그림(fix)이 있으면 그것을 그림 1 로 두고 적은 것만 고치고, 본보기(pics)만 있으면 새로 그리고, 아무것도 없으면 글로만 그린다"""
    film.gate("look", [sid])
    steps = []
    for i, q in enumerate(items):
        name, pics = "%s-ask%d-" % (sid, i + 1), []
        if q["fix"]:
            im = film.Image.open(q["fix"]).convert("RGB")
            pics.append(film.send(im if im.size == (film.CW, film.CH) else film.pad(im if im.size == (film.W, film.H) else film.to(im, film.W, film.H)), name + "0"))
        for k, f in enumerate(q["pics"]):
            im = film.Image.open(f).convert("RGB")
            im.thumbnail((1536, 1536))
            pics.append(film.send(im, name + str(k + 1)))
        end = " Keep everything else, the people, the camera, the background and the light exactly the same." if q["fix"] else " The picture looks like %s. No text, no border, not a collage." % film.STYLE
        s = dict(prompt=film.short(("Create a completely new picture; the other pictures are only references. " if pics and not q["fix"] else "") + q["prompt"] + end, 4000), seed=seed + i, out="%s-look_c%d_s%d" % (sid, i + 1, seed + i))
        if pics:
            s.update(do="edit" if q["fix"] else "paint", images=pics, w=film.CW, h=film.CH, steps=q["steps"], sizes=[1.0] * bool(q["fix"]) + q["sizes"], **({} if q["fix"] else {"first": q["sizes"][0]}))
        else:
            s.update(do="t2i" if q["steps"] < 20 else "full", w=film.W // 16 * 16, h=film.H // 16 * 16, **({} if q["steps"] < 20 else {"steps": q["steps"]}))
        steps.append(s)
    if not film.comfy.make({"look_" + sid: steps}):
        sys.exit("작업에 잘못이 있어 올리지 않았습니다.")
    film.note("make", job="look_" + sid, by="Claude", items=[dict(out=s["out"], kind=s["do"], seed=s["seed"], prompt=s["prompt"]) for s in steps])


out = {}
if WHAT == "status":
    out = status()
elif WHAT == "history":
    out = history()
elif WHAT == "approve":                                            # 사람이 웹앱에서 누른 승인. 말이 없으면 무엇을 눌렀는지 적는다
    if K.get("on") and set(K["on"]) <= set(K.get("fresh", [])):     # 다른 화면을 고치면 파일의 때는 새로워지지만, 이 화면은 지은 그대로다(engine.py 의 지문으로 확인)
        film.old = lambda *_: False
    if K.get("later"):                                              # 큰 Blender 파일은 승인한 뒤에 따로 저장한다(engine.py 의 approve)
        film.keep_blend = lambda *_: ""
    text, why = quiet(film.do_approve, *K["what"], *K.get("on", []), {"said": K["said"]})
    out = {"ok": not why, "why": why}
elif WHAT == "look":                                               # 사용자가 준 그림이나 고른 후보를 기준 이미지로
    text, why = quiet(film.do_look, [K["sid"]], {"from": K["file"]}) if K.get("own") else quiet(film.do_pick, ["%s=%s-look" % (K["file"], K["sid"])], "")
    if not why and K.get("said"):
        text, why = quiet(film.do_approve, "look", K["sid"], {"said": K["said"]})
    out = {"ok": not why, "why": why}
elif WHAT == "ready":                                              # 기준 이미지를 그려도 되는가(샷 표와 그 화면의 레퍼런스를 승인받았는가)
    text, why = quiet(film.gate, "look", [K["sid"]])
    out = {"ok": not why, "why": why}
elif WHAT == "draw":
    text, why = quiet(draw, K["sid"], K["items"], K["seed"])
    out = {"ok": not why, "why": "\n".join([why] + [x.strip() for x in text.splitlines() if "잘못:" in x])}
elif WHAT == "face":                                               # 인물의 기준 그림: 직접 넣은 사진은 그대로, 후보는 고른 것
    text, why = quiet(film.do_ref, K["who"], {"from": K["file"], "as": "is"}) if K.get("own") else quiet(film.do_pick, ["%s=%s-front" % (K["file"], K["who"])], "")
    if not why:
        text, why = quiet(film.do_approve, "face", K["who"], {"said": K["said"]})
    out = {"ok": not why, "why": why}
elif WHAT == "photo":                                              # 앞서 그린 사진으로 되돌리기
    text, why = quiet(film.do_pick, ["%s=%s" % (K["file"], K["key"])], "")
    out = {"ok": not why, "why": why}
elif WHAT == "try":                                                # 넣기 전에 지어 보기(studio.py try): 따로 베낀 폴더에서만 부른다. 승인을 묻지 않고, 아무 승인도 남기지 않는다
    if os.path.basename(os.path.dirname(ROOT)) != ".시험":
        sys.exit("시험 폴더에서만 할 수 있습니다")
    text, why = quiet(film.do_stage, "build", "guides", "preview", *K["sids"])
    out = {"ok": not why, "why": why, "bad": {i: [b for b in film.facts().get(i, {}).get("bad", []) if "cast 에 없는" not in b] for i in K["sids"]} if not why else {}}
    print(text)
elif WHAT == "blend":                                              # 직접 만든 Blender 파일에 무엇이 들어 있나. 사본을 out/ 에 둔다
    box = {}
    text, why = quiet(lambda: box.update(film.look_in(K["src"], K.get("of", ""))))
    out = {"ok": not why, "why": why, "info": box}
elif WHAT == "blender":
    out = {"exe": film.blender() or ""}
elif WHAT == "frames":
    out = {"frames": ["%s_%s" % (K["sid"], t) for t in film.tags(K["sid"])]}
elif WHAT == "took":                                               # 만들어 둔 것 가운데 다른 것을 골랐다
    film.note("take", name=K["sid"], file=K["file"], model=K["model"], fit="", bad=[])
    out = {"ok": True}
elif WHAT == "record":
    text, why = quiet(film.do_record, {k: v for k, v in K.items() if v})
    out = {"ok": not why, "why": why}
print("@@" + json.dumps(out, ensure_ascii=False))
