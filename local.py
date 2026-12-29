# -*- coding: utf-8 -*-
"""실사 노드에서 고르는 영상 모델들. 모두 GPU 서버에 받아 둔 로컬 모델이고, 서버의 GPU 대기열을 함께 쓴다.
새 모델은 MODELS 에 한 줄을 더하거나, 화면의 '내 워크플로우 더하기'로 ComfyUI 에서 내보낸 API 형식 파일을 올린다(작품 폴더 밖의 내모델/ 에 남아 모든 작품에서 쓴다).
이용 조건은 2026-12-24·28 에 원문으로 확인한 것이다."""
import json
import os
import re

import h3

HERE = os.path.dirname(os.path.abspath(__file__))
MINE = os.path.join(HERE, "내모델")
UMT, VAE = "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "Wan2_1_VAE_bf16.safetensors"
WAN = [("text_encoders", UMT), ("vae", VAE)]
MODELS = [  # follow: BLOCKOUT 의 움직임을 따라가는가 · sound: 소리까지 만드는가 · most: 한 화면의 최대 초(0 = 제한 없음)
    dict(id="vace", name="Wan 2.1 VACE", follow=True, sound=False, most=0, draft="draft", final="realmove", finish=True, terms="Apache-2.0 · 상업용 가능", about="BLOCKOUT 을 가장 정확히 따라갑니다. 길이 제한이 없습니다. 소리는 다 만든 뒤 LTX-2.5 로 화면에 맞춰 넣습니다.",
         files=[("diffusion_models", "wan2.1_vace_14B_fp16.safetensors"), ("loras", "lightx2v_T2V_14B_cfg_step_distill_v2_lora_rank64_bf16.safetensors")] + WAN),
    dict(id="fun22", name="Wan 2.2 Fun Control", follow=True, sound=False, most=5, draft="fun22draft", final="fun22", finish=True, terms="Apache-2.0 · 상업용 가능", about="BLOCKOUT 의 움직임을 그대로 따라갑니다. 첫 사진만 씁니다. 영상 만들기가 빠릅니다.",
         files=[("diffusion_models", "wan2.2_fun_control_high_noise_14B_fp8_scaled.safetensors"), ("diffusion_models", "wan2.2_fun_control_low_noise_14B_fp8_scaled.safetensors"), ("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors"), ("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors")] + WAN),
    dict(id="wan22", name="Wan 2.2 I2V", follow=False, sound=False, most=5, draft="wan22draft", final="wan22", finish=True, terms="Apache-2.0 · 상업용 가능", about="첫 사진에서 끝 사진까지 글을 보고 스스로 움직입니다. 동작이 정해진 화면에서는 없던 움직임이나 물건을 지어내기도 합니다.",
         files=[("diffusion_models", "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors"), ("diffusion_models", "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors"), ("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors"), ("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors")] + WAN),
    dict(id="ltx25", name="LTX-2.5", follow=False, sound=True, most=20, draft="ltxdraft", final="ltxfinal", finish=False, terms="연 매출 1천만 달러를 넘으면 유료", about="소리까지 한 번에 만들고 얼굴과 표정이 자연스럽습니다. 사이의 움직임은 모델이 만들어, 주먹질처럼 정해진 동작은 어긋날 수 있습니다.",
         files=[("diffusion_models", "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"), ("text_encoders", "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"), ("vae", "ltx-2.5-video-vae-bf16.safetensors"), ("vae", "ltx-2.5-audio-vae-bf16.safetensors")]),
    dict(id="ltxdepth", name="LTX-2.3 따라가기", follow=True, sound=True, most=10, draft="ltx23draft", final="ltx23", finish=False, terms="연 매출 1천만 달러를 넘으면 유료", about="BLOCKOUT 을 따라가면서 소리까지 만듭니다. 정확함은 VACE 보다 조금 덜합니다.",
         files=[("checkpoints", "ltx-2.3-22b-distilled-fp8.safetensors"), ("loras", "ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors"), ("text_encoders", "gemma_3_12B_it_fp4_mixed.safetensors")]),
    dict(id="h3", name="MiniMax H3", follow=True, sound=True, most=15, draft="h3draft", final="h3", finish=False, terms="한국은 라이선스에서 빠져 있어 MiniMax 의 허가가 필요", about="소리까지 한 번에 만듭니다. 5초보다 긴 화면에 맞춰 학습됐습니다.", permit=True, files=[(d, f) for d, f, _, _ in h3.FILES]),
]


def _n(kind, title, **i):
    return {"class_type": kind, "inputs": i, "_meta": {"title": title}}


def _wan22(control, dense=True):
    """Wan 2.2 14B: 앞 단계 모델과 뒤 단계 모델이 이어 그린다(빠른 판 4단계). control 이면 BLOCKOUT 영상을 따라가고 첫 사진은 본보기, 아니면 첫 사진에서 끝 사진으로"""
    kind, shift = "fun_control" if control else "i2v", 8 if control else 5
    g = {"1": _n("UNETLoader", "앞 단계 모델", unet_name="wan2.2_%s_high_noise_14B_fp8_scaled.safetensors" % kind, weight_dtype="default"), "2": _n("UNETLoader", "뒤 단계 모델", unet_name="wan2.2_%s_low_noise_14B_fp8_scaled.safetensors" % kind, weight_dtype="default"),
         "3": _n("LoraLoaderModelOnly", "빠른 판(앞)", lora_name="wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", strength_model=1.0, model=["1", 0]), "4": _n("LoraLoaderModelOnly", "빠른 판(뒤)", lora_name="wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", strength_model=1.0, model=["2", 0]),
         "5": _n("ModelSamplingSD3", "흐름(앞)", shift=shift, model=["3", 0]), "6": _n("ModelSamplingSD3", "흐름(뒤)", shift=shift, model=["4", 0]),
         "7": _n("CLIPLoader", "글 읽기", clip_name=UMT, type="wan", device="default"), "8": _n("VAELoader", "영상 압축기", vae_name=VAE), "9": _n("CLIPTextEncode", "지시문", text="", clip=["7", 0]),
         "10": _n("CLIPTextEncode", "빼는 글", text="blurry, deformed hands, extra limbs, still image, subtitles, worst quality", clip=["7", 0]), "11": _n("LoadImage", "첫 사진", image="first.png")}
    if control:
        g["12"], g["13"] = _n("LoadVideo", "BLOCKOUT", file="depth.mp4"), _n("GetVideoComponents", "펼치기", video=["12", 0])
        g["14"] = _n("Wan22FunControlToVideo", "BLOCKOUT 따라가기", positive=["9", 0], negative=["10", 0], vae=["8", 0], width=1280, height=704, length=81, batch_size=1, ref_image=["11", 0], control_video=["13", 0])
    else:
        g["12"] = _n("LoadImage", "끝 사진", image="last.png")
        g["14"] = _n("WanFirstLastFrameToVideo", "첫 사진에서 끝 사진으로", positive=["9", 0], negative=["10", 0], vae=["8", 0], width=1280, height=704, length=81, batch_size=1, start_image=["11", 0], end_image=["12", 0])
    step = lambda m, a, b, lat: _n("KSamplerAdvanced", "그리기 %d~%d" % (a, b), model=[m, 0], add_noise="enable" if a == 0 else "disable", noise_seed=1, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", positive=["14", 0], negative=["14", 1], latent_image=lat, start_at_step=a, end_at_step=b, return_with_leftover_noise="enable" if b < 4 else "disable")  # noqa: E731
    g["15"], g["16"] = step("5", 0, 2, ["14", 2]), step("6", 2, 4, ["15", 0])
    g["17"] = _n("VAEDecode", "펼치기", samples=["16", 0], vae=["8", 0])
    if dense:
        g["18"] = _n("FrameInterpolationModelLoader", "보간 모델", model_name="rife_v4.26.safetensors")
        g["19"] = _n("FrameInterpolate", "촘촘하게", interp_model=["18", 0], images=["17", 0], multiplier=3)
    g["20"] = _n("CreateVideo", "영상으로", images=["19", 0] if dense else ["17", 0], fps=48 if dense else 16, bit_depth=8, color_space="sRGB", codec="none")
    g["21"] = _n("SaveVideo", "저장", video=["20", 0], filename_prefix="wan22", format="mp4", **{"format.codec": "h264", "format.codec.encoding": "re-encode", "format.codec.encoding.crf": 10.0})
    return g


def mine():
    """사용자가 올린 워크플로우 모델들"""
    out = []
    for f in sorted(os.listdir(MINE)) if os.path.isdir(MINE) else []:
        if f.endswith(".card.json"):
            with open(os.path.join(MINE, f), encoding="utf-8") as q:
                out.append(json.load(q))
    return out


def every():
    return MODELS + [m["model"] for m in mine()]


def flows():
    """작품의 scene/ 에 둘 워크플로우: 이름 → 그래프"""
    out = {**h3.flows(), "fun22": _wan22(True, False), "wan22": _wan22(False, False), "fun22draft": _wan22(True), "wan22draft": _wan22(False)}
    for m in mine():
        out[m["model"]["id"]] = m["graph"]
    return out


def cards(w, h, dw, dh):
    """film.py 가 읽는 모델 카드"""
    q = lambda x, k: max(k, round(x / k) * k)  # noqa: E731
    still = {"still": "trace"}
    wan = {"how": "flow", "sound": False, "fps": 16, "frames": "4n+1", "sec": [1, 5], **still}
    put = {"9.text": "prompt", "14.width": "w", "14.height": "h", "14.length": "n", "15.noise_seed": "seed", "16.noise_seed": "seed", "11.image": "first"}
    ltx = {"how": "comfy", "do": "video", "takes": ["first", "mid", "last"], "sound": True, "fps": 24, "frames": "8n+1", "sec": [1, 20], "camera": "slow", **still}
    out = {**h3.cards(w, h, dw, dh),
           "ltxfinal": dict(ltx, size=[q(w * 1.5, 64), q(h * 1.5, 32)]), "ltxdraft": dict(ltx, size=[q(w, 64), q(h, 32)]),
           "ltx23": {"how": "comfy", "do": "ltxdepth", "takes": ["depth", "first", "mid", "last"], "sound": True, "size": [q(w, 64), q(h, 32)], "fps": 24, "frames": "8n+1", "sec": [1, 10], "camera": "free", "bones": True, **still}}
    out["ltx23draft"] = dict(out["ltx23"], size=[q(dw, 64), q(dh, 32)])
    for name, size in (("", [w, h]), ("draft", [dw, dh])):
        out["fun22" + name] = dict(wan, file="scene/fun22%s.json" % name, set=dict(put, **{"12.file": "depth"}), takes=["depth", "first"], size=size, camera="free", bones="bare")
        out["wan22" + name] = dict(wan, file="scene/wan22%s.json" % name, set=dict(put, **{"12.image": "last"}), takes=["first", "last"], size=size, camera="slow")
    for m in mine():
        out[m["model"]["id"]] = dict(m["card"], **still)
    return out


def have(comfy):
    """모델마다 서버에 없는 파일"""
    lists = {}
    out = []
    for m in every():                                               # 서버에 이미 받아 둔 것만 쓴다. 웹앱이 모델을 새로 받지는 않는다
        lost = []
        for d, f in m.get("files", []):
            if d not in lists:
                lists[d] = set(comfy("/models/" + d))
            if f not in lists[d]:
                lost.append(f)
        out.append({**{k: v for k, v in m.items() if k not in ("files", "draft", "final")}, "lost": lost, "ok": not [f for f in lost if m["id"] != "h3" or f != h3.FOLLOW]})
    return out


def card(model, quality, comfy):
    """그 모델과 화질의 카드 이름"""
    m = next((m for m in every() if m["id"] == {"comfy": "vace"}.get(model, model)), None)
    if m is None:
        raise ValueError("없는 모델입니다: " + str(model))
    c = m[quality]
    return (h3.pick(c, comfy) if model == "h3" else c), m


# ── 내 워크플로우 더하기 ──
GUESS = [  # (값 이름, 노드 종류, 칸) — 흔한 노드에서 넣을 자리를 스스로 찾는다
    ("prompt", r"CLIPTextEncode$|TextEncode|ImageToVideo$", r"^(text|prompt)$"), ("seed", r"KSampler|RandomNoise|Sampler", r"^(seed|noise_seed)$"), ("w", r".", r"^width$"), ("h", r".", r"^height$"), ("n", r".", r"^(length|frames|num_frames|frames_number)$"),
    ("fps", r"CreateVideo|VideoCombine", r"^(fps|frame_rate)$")]


def guess(g):
    """API 형식 워크플로우에서 사진·글·크기·길이·씨앗을 넣을 칸을 찾는다 → {"5.image": "first", …}"""
    at, used = {}, set()
    pics = [i for i, v in g.items() if v["class_type"] == "LoadImage"]
    words = lambda i: (g[i].get("_meta") or {}).get("title", "").lower()  # noqa: E731
    order = sorted(pics, key=lambda i: (any(x in words(i) for x in ("last", "end", "끝")), int(re.sub(r"\D", "", i) or 0)))
    for i, name in zip(order, ("first", "last")):
        at[i + ".image"] = name
    for i, v in g.items():
        if v["class_type"] == "LoadVideo" and "depth" not in at.values():
            at[i + ".file"] = "depth"
        for name, kind, slot in GUESS:
            for k, x in v["inputs"].items():
                if re.search(kind, v["class_type"]) and re.match(slot, k) and not isinstance(x, list) and (name not in used or name in ("w", "h", "n", "seed")):
                    if name == "prompt" and re.search(r"neg|빼는|부정", words(i)):
                        continue
                    at["%s.%s" % (i, k)] = name
                    used.add(name)
    return at


def add(title, g, terms=""):
    """워크플로우를 모델로 등록한다. 돌려줌: 카드"""
    if not isinstance(g, dict) or not all(isinstance(v, dict) and "class_type" in v for v in g.values()):
        raise ValueError("ComfyUI 의 '내보내기(API)' 로 저장한 파일이 아닙니다. 메뉴에서 Export (API) 를 골라 저장해 주세요.")
    at = guess(g)
    if "first" not in at.values() or not any(v["class_type"] in ("SaveVideo", "VHS_VideoCombine") for v in g.values()):
        raise ValueError("첫 사진을 받는 LoadImage 와 결과를 저장하는 SaveVideo 가 있어야 합니다.")
    size = [next((g[k.split(".")[0]]["inputs"][k.split(".")[1]] for k, v in at.items() if v == x), 0) for x in "wh"]
    fps = next((g[k.split(".")[0]]["inputs"][k.split(".")[1]] for k, v in at.items() if v == "fps"), 24)
    mid = "my" + re.sub(r"\W", "", title.lower().encode("ascii", "ignore").decode())[:12] + "%d" % (len(mine()) + 1)
    sound = any("Audio" in v["class_type"] for v in g.values())
    c = {"how": "flow", "file": "scene/%s.json" % mid, "set": at, "takes": (["depth"] if "depth" in at.values() else []) + [k for k in ("first", "last") if k in at.values()], "sound": sound, "size": [int(x) or y for x, y in zip(size, (1280, 704))], "fps": int(fps) if fps else 24, "frames": "4n+1", "sec": [1, 3600],
         "camera": "free" if "depth" in at.values() else "slow", **({"bones": True} if "depth" in at.values() else {})}
    m = dict(id=mid, name=title[:40], follow="depth" in at.values(), sound=sound, most=0, draft=mid, final=mid, finish=False, terms=terms or "직접 확인", about="직접 올린 워크플로우입니다.", files=[], own=True)
    os.makedirs(MINE, exist_ok=True)
    with open(os.path.join(MINE, mid + ".card.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"model": m, "card": c, "graph": g}, f, ensure_ascii=False, indent=1)
    return {"id": mid, "set": at}
