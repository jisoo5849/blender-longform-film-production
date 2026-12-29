# -*- coding: utf-8 -*-
"""로컬 생성 모델 MiniMax H3. GPU 서버의 ComfyUI 에 들어 있는 H3 전용 노드로 만든다(서버의 GPU 대기열을 함께 쓴다).

- 첫 사진과 끝 사진을 묶고, BLOCKOUT 의 깊이 영상(가까운 사람은 뼈대)을 Fun ControlNet 으로 따라가게 하고, 소리까지 한 번에 만든다. 학습된 길이는 5~15초다.
- ControlNet 파일이 서버에 없으면 첫·끝 사진만 묶는다. 그 사이의 움직임은 모델이 지어낸다.
- 이용 조건: H3 커뮤니티 라이선스는 한국을 제외한다(LICENSE 정의 5, II, V.4. 2026-12-28 에 원문으로 확인). 허가를 받았다고 표시해야 웹앱이 실행한다.
구성은 ComfyUI 공식 예제 video_minimax_h3_i2v 와 video_minimax_h3_fun_controlnet_union 을 따랐다."""

FORM = "https://platform.minimax.io/h3-license"
FILES = [  # (폴더, 파일, 크기 GB, 하는 일)
    ("diffusion_models", "minimax_h3_fl2va_pruned_int8_convrot.safetensors", 20.97, "본체"),
    ("text_encoders", "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", 15.69, "글 읽기"),
    ("vae", "minimax_h3_video_vae_int8_convrot.safetensors", 2.81, "화면"),
    ("vae", "minimax_h3_audio_vae_fp32.safetensors", 0.61, "소리"),
    ("loras", "minimax_h3_fl2v_turbo_4step_v1.3_768p_comfyui_bf16.safetensors", 1.96, "빠른 초안"),
    ("model_patches", "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors", 2.30, "BLOCKOUT 따라가기"),
]
MAIN, TEXT, SEE, HEAR, FAST, FOLLOW = [f for _, f, _, _ in FILES]


def graph(follow, fast):
    """API 형식의 워크플로우. 값은 카드의 set 이 바꿔 넣는다(film.py 의 '가진 워크플로우 쓰기')"""
    n = lambda kind, title, **i: {"class_type": kind, "inputs": i, "_meta": {"title": title}}  # noqa: E731
    model = ["11", 0] if fast else ["1", 0]
    g = {
        "1": n("UNETLoader", "H3 본체", unet_name=MAIN, weight_dtype="default"),
        "2": n("CLIPLoader", "글 읽기", clip_name=TEXT, type="minimax", device="default"),
        "3": n("VAELoader", "화면 압축기", vae_name=SEE),
        "4": n("VAELoader", "소리 압축기", vae_name=HEAR),
        "5": n("LoadImage", "첫 사진", image="first.png"),
        "6": n("LoadImage", "끝 사진", image="last.png"),
        "7": n("MiniMaxH3ImageToVideo", "첫 사진과 끝 사진 묶기", clip=["2", 0], vae=["3", 0], prompt="", width=1280, height=704, length=124, first_frame=["5", 0], last_frame=["6", 0]),
        "13": n("BasicScheduler", "단계", scheduler="simple", steps=4 if fast else 20, denoise=1.0, model=["12", 0] if follow else model),
        "14": n("BasicGuider", "안내", model=["12", 0] if follow else model, conditioning=["7", 0]),
        "15": n("KSamplerSelect", "그리는 법", sampler_name="res_multistep"),
        "16": n("RandomNoise", "씨앗", noise_seed=1),
        "17": n("SamplerCustomAdvanced", "그리기", noise=["16", 0], guider=["14", 0], sampler=["15", 0], sigmas=["13", 0], latent_image=["7", 1]),
        "18": n("VAEDecode", "화면 펼치기", samples=["17", 0], vae=["3", 0]),
        "19": n("VAEDecodeAudio", "소리 펼치기", samples=["17", 0], vae=["4", 0]),
        "20": n("CreateVideo", "영상으로", images=["18", 0], audio=["19", 0], fps=24, bit_depth=8, color_space="sRGB", codec="none"),
        "21": {"class_type": "SaveVideo", "inputs": {"video": ["20", 0], "filename_prefix": "h3", "format": "auto", "codec": "auto", "format.codec": "auto"}, "_meta": {"title": "저장"}},
    }
    if fast:
        g["11"] = n("LoraLoaderModelOnly", "빠른 판(4단계)", lora_name=FAST, strength_model=1.0, model=["1", 0])
    if follow:
        g["8"] = n("LoadVideo", "BLOCKOUT 의 깊이 영상", file="depth.mp4")
        g["9"] = n("GetVideoComponents", "깊이 영상 펼치기", video=["8", 0])
        g["10"] = n("ModelPatchLoader", "BLOCKOUT 을 따르게 하는 모델", name=FOLLOW)
        g["12"] = n("MiniMaxH3FunControlNetApply", "BLOCKOUT 따라가기", model=model, model_patch=["10", 0], vae=["3", 0], strength=1.0, start_percent=0.0, end_percent=1.0, control_video=["9", 0])
    return g


NAMES = {"h3": (True, False), "h3draft": (True, True), "h3ends": (False, False), "h3endsdraft": (False, True)}


def flows():
    return {k: graph(*v) for k, v in NAMES.items()}


def cards(w, h, dw, dh):
    """모델 카드. 크기는 32 의 배수, 길이는 17n+5 장"""
    q = lambda x: max(32, round(x / 32) * 32)  # noqa: E731
    out = {}
    for k, (follow, fast) in NAMES.items():
        put = {"5.image": "first", "6.image": "last", "7.prompt": "prompt", "7.width": "w", "7.height": "h", "7.length": "n", "16.noise_seed": "seed"}
        out[k] = {"how": "flow", "file": "scene/%s.json" % k, "set": dict(put, **({"8.file": "depth"} if follow else {})), "still": "trace", "takes": (["depth"] if follow else []) + ["first", "last"],
                  "sound": True, "size": [q(dw), q(dh)] if fast else [q(w), q(h)], "fps": 24, "frames": "17n+5", "sec": [2, 15], "camera": "free" if follow else "slow", **({"bones": True} if follow else {})}      # bones: 제어 모델이 뼈대도 받는다(공식 예제). 가까운 사람은 뼈대로 넘긴다
    return out


def have(comfy):
    """서버에 있는 것과 없는 것"""
    lists = {d: set(comfy("/models/" + d)) for d in {f[0] for f in FILES}}
    return [{"folder": d, "file": f, "gb": gb, "what": what, "ok": f in lists[d]} for d, f, gb, what in FILES]


def pick(card, comfy):
    """ControlNet 이 없으면 첫·끝 사진만 묶는 쪽으로"""
    H = {x["file"]: x["ok"] for x in have(comfy)}
    lost = [f for f in (MAIN, TEXT, SEE, HEAR) if not H[f]]
    if lost:
        raise RuntimeError("서버에 H3 파일이 없습니다: %s. MiniMax_H3_받기/h3_받기.sh 로 받으세요" % ", ".join(lost))
    if card.endswith("draft") and not H[FAST]:
        card = card[:-5]
    return card if H[FOLLOW] else card.replace("h3", "h3ends", 1)
