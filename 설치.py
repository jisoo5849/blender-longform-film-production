# -*- coding: utf-8 -*-
"""설치.cmd 가 부른다. 이 컴퓨터에서 웹앱을 쓸 준비를 한다. 여러 번 눌러도 된다: 이미 된 것은 건너뛴다.
1 파이썬 꾸러미(.venv)  2 ffmpeg · Blender  3 ComfyUI 와 Ollama 의 주소  4 켜기"""
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import link  # noqa: E402

VENV = os.path.join(HERE, ".venv")
PY = os.path.join(VENV, "Scripts", "python.exe")


def say(t=""):
    print(t, flush=True)


def yes(q):
    return input(q + " (Y/n) ").strip().lower() in ("", "y", "yes", "ㅛ", "네", "예")


# ── 1. 파이썬 꾸러미 ──
def packages():
    """이 폴더 안에만 깐다. 이 컴퓨터의 다른 파이썬은 건드리지 않는다"""
    want = "import numpy, scipy, PIL"
    if os.path.exists(PY) and subprocess.run([PY, "-c", want], capture_output=True).returncode == 0:
        return say("   이미 되어 있습니다.")
    if not os.path.exists(PY) or subprocess.run([PY, "-c", ""], capture_output=True).returncode:
        subprocess.run([sys.executable, "-m", "venv", "--clear", VENV], check=True)
    subprocess.run([PY, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", os.path.join(HERE, "requirements.txt")], check=True)
    say("   됐습니다.")


# ── 2. 프로그램 ──
def fresh_path():
    """방금 깐 프로그램이 보이게 PATH 를 다시 읽는다"""
    import winreg
    got = []
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                got.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
        except OSError:
            pass
    have = os.environ.get("PATH", "")
    os.environ["PATH"] = os.pathsep.join([have] + [p for g in got for p in g.split(os.pathsep) if p and p not in have.split(os.pathsep)])


def blender():
    return shutil.which("blender") or next(iter(sorted(glob.glob(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Blender Foundation", "Blender *", "blender.exe")), reverse=True)), None)


def winget(name, pid, site):
    """돌려줌: 깔았는가"""
    if not shutil.which("winget"):
        say("   이 컴퓨터에는 winget 이 없습니다. %s 를 직접 설치해 주세요: %s" % (name, site))
        return False
    subprocess.run(["winget", "install", "-e", "--id", pid, "--accept-source-agreements", "--accept-package-agreements"])
    fresh_path()
    return True


def programs():
    """돌려줌: 아직 없는 것"""
    fresh_path()
    need = [x for x in (("ffmpeg", "Gyan.FFmpeg", "https://www.gyan.dev/ffmpeg/builds/", lambda: shutil.which("ffmpeg")), ("Blender", "BlenderFoundation.Blender", "https://www.blender.org/download/", blender)) if not x[3]()]
    if not need:
        say("   ffmpeg 와 Blender 가 모두 있습니다.")
        return []
    say("   없는 것: " + ", ".join(x[0] for x in need))
    if yes("   지금 설치할까요? 각 프로그램의 이용 약관에 동의하는 것이 됩니다."):
        for name, pid, site, _ in need:
            say("   %s 설치 중… (허용할지 묻는 창이 뜨면 '예')" % name)
            winget(name, pid, site)
    left = [x[0] for x in need if not x[3]()]
    say("   됐습니다." if not left else "   아직 없는 것: %s. 설치한 뒤 이 파일을 다시 눌러 주세요." % ", ".join(left))
    return left


# ── 3. ComfyUI 와 Ollama ──
def tidy(t):
    t = t.strip().rstrip("/")
    return t if not t or "://" in t else "http://" + t


def where():
    """주소를 묻고 적어 둔다. 돌려줌: ComfyUI 에 닿는가"""
    old = link.kept()
    usual = old.get("comfyui") or "http://127.0.0.1:8188"
    while True:
        comfy = tidy(input("   ComfyUI 의 주소 (그냥 Enter 면 %s, 없거나 나중에 하려면 N): " % usual))
        if comfy.lower() in ("http://n", "http://ㅜ"):
            say("   ComfyUI 없이도 BLOCKOUT 까지는 볼 수 있습니다.")
            return False
        comfy = comfy or usual
        if link.says(comfy + "/system_stats", 5):
            break
        say("   %s 에 닿지 않습니다. ComfyUI 를 켰는지, 주소가 맞는지 보고 다시 적어 주세요." % comfy)
    say("   ComfyUI 에 닿았습니다.")
    usual = old.get("ollama") or "http://127.0.0.1:11434"
    llm = tidy(input("   Ollama 의 주소 (그냥 Enter 면 %s. 없어도 됩니다): " % usual)) or usual
    say("   Ollama 에 닿았습니다." if link.says(llm + "/api/version", 5) else "   Ollama 에는 닿지 않습니다. 없으면 ComfyUI 의 작은 모델로 대신합니다.")
    link.save(comfy, llm)
    return True


def main():
    say("\nBLOCKOUT 스튜디오 설치\n" + "─" * 40)
    say("\n[1/3] 파이썬 꾸러미 (처음에는 몇 분 걸립니다)")
    packages()
    say("\n[2/3] ffmpeg 와 Blender")
    left = programs()
    say("\n[3/3] ComfyUI 와 Ollama")
    good = where()
    say("\n" + "─" * 40)
    if left or not good:
        say("덜 된 것이 있습니다: " + ", ".join(left + ([] if good else ["ComfyUI 잇기"])) + ". 준비되면 설치.cmd 를 다시 눌러 주세요.")
        say("그동안에도 웹앱은 열립니다.")
    else:
        say("설치가 끝났습니다. 다음부터는 실행.cmd 를 두 번 누르면 됩니다.")
    if "--no-open" not in sys.argv and yes("지금 웹앱을 켤까요?"):
        subprocess.Popen(["cmd", "/c", "start", "", os.path.join(HERE, "실행.cmd")], cwd=HERE)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("\n설치하다가 멈췄습니다. 인터넷 연결을 확인하고 설치.cmd 를 다시 눌러 주세요. 같은 곳에서 또 멈추면 위의 글로 찾아보세요.")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\n그만두었습니다. 설치.cmd 를 다시 누르면 이어서 합니다.")
