# -*- coding: utf-8 -*-
"""다른 작업자가 링크로 들어오는 문. 주인이 켤 때만 열리고, 들어오는 말(코드)이 맞아야 한다.
같은 네트워크와 Tailscale 에서 온 것만 받는다. 그 밖에서 온 것에는 답하지 않는다.
들어온 사람은 작품을 보고 고치고 만들 수 있지만, 이 컴퓨터의 폴더·설정·다운로드·원본 동작 파일에는 닿지 못한다."""
import json
import os
import secrets
import socket
import subprocess
import sys
import time

import link

HERE = os.path.dirname(os.path.abspath(__file__))
TOLD = [x.strip() for x in os.environ.get("BLOCKOUT_ADDRESS", "").split(",") if x.strip()]      # Docker 안에서는 바깥 주소를 알 수 없어 적어 준 것을 쓴다
ON = {"on": False, "code": "", "role": "edit", "port": 0}
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"                        # 코드에 쓰는 글자. 헷갈리는 I·O·0·1 은 뺀다
GUEST = {}                                                         # 표 → {name, ip, t, role}
WRONG = {}                                                         # 주소 → 틀린 때들


def mine(target):
    """그쪽으로 나갈 때 쓰는 내 주소"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target, 9))                                      # 보내지는 않는다. 어느 주소로 나갈지만 본다
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def tail(ip):
    """Tailscale 주소인가(100.64.0.0/10)"""
    p = ip.split(".")
    return len(p) == 4 and p[0] == "100" and 64 <= int(p[1]) <= 127


def places():
    """들어올 수 있는 주소 → [(이름, IP)]"""
    if TOLD:
        return [("밖에서 (Tailscale)" if tail(ip) else "같은 네트워크", ip) for ip in TOLD]
    out, a, b = [], mine("192.0.2.1"), mine("100.100.100.100")      # 앞은 설명서용 주소(인터넷으로 나가는 쪽), 뒤는 Tailscale 의 주소
    if a and not tail(a) and not a.startswith("127."):
        out.append(("같은 네트워크", a))
    if b and tail(b):
        out.append(("밖에서 (Tailscale)", b))
    return out


def allowed(ip):
    """이 주소에서 온 것을 받을까"""
    if ip.startswith("127.") or tail(ip) or TOLD:                    # Docker 안에서는 누가 와도 Docker 의 주소로 보인다. 대신 compose.yaml 이 적어 준 주소로 온 것만 넘겨주고, 코드는 그대로 맞아야 한다
        return True
    return any(ip.rsplit(".", 1)[0] == p.rsplit(".", 1)[0] for n, p in places() if n == "같은 네트워크")


def links():
    return [{"name": n, "url": "http://%s:%d/?join=%s" % (ip, ON["port"], ON["code"])} for n, ip in places()] if ON["on"] else []


def turn(on, port, role="edit", code="", fresh=False):
    """켜고 끄기. 끄면 들어와 있던 사람도 모두 나간다. 링크(코드)는 껐다 켜도, 웹앱을 다시 켜도 그대로다(저장소와 메신저에 적어 둔 링크가 살아 있게).
    code = 적어 둔 코드. fresh = 새 링크로 바꾼다: 전 링크는 못 쓰게 되고 들어와 있던 사람은 모두 나간다"""
    if on and (fresh or not ON["on"]):
        code = str(code or "")
        same = not fresh and len(code) == 10 and set(code) <= set(LETTERS)
        ON.update(on=True, code=code if same else "".join(secrets.choice(LETTERS) for _ in range(10)), port=port)
    if fresh or not on:
        GUEST.clear()
    if not on:
        ON.update(on=False, code="")
    ON["role"] = role if role in ("edit", "view") else "edit"
    for g in GUEST.values():
        g["role"] = ON["role"]
    return state()


def state():
    now = time.time()
    return {"on": ON["on"], "role": ON["role"], "links": links(), "guests": [{"name": g["name"], "ago": round(now - g["t"])} for g in GUEST.values() if now - g["t"] < 3600], "rule": rule(), "port": ON["port"]}


def join(code, name, ip):
    """코드가 맞으면 표를 준다. 여러 번 틀리면 잠시 막는다"""
    now = time.time()
    WRONG[ip] = [t for t in WRONG.get(ip, []) if now - t < 600]
    if len(WRONG[ip]) >= 12:
        raise ValueError("여러 번 틀렸습니다. 10분 뒤에 다시 해 주세요")
    if not ON["on"] or not secrets.compare_digest(str(code or "").strip().upper().encode(), ON["code"].encode()):
        WRONG[ip].append(now)
        raise ValueError("들어오는 코드가 맞지 않습니다. 초대한 사람에게 새 링크를 받아 주세요")
    t = secrets.token_urlsafe(24)
    GUEST[t] = {"name": str(name or "").strip()[:20] or "손님", "ip": ip, "t": now, "role": ON["role"]}
    return t


def guest(cookie):
    """표를 가진 사람"""
    t = next((x.split("=", 1)[1] for x in (cookie or "").split("; ") if x.startswith("blockout=")), "")
    g = GUEST.get(t) if ON["on"] else None
    if g:
        g["t"] = time.time()
    return g


def rule():
    """Windows 방화벽에 문을 여는 명령. 주인이 직접 관리자 권한으로 돌린다.
    처음 켤 때 Windows 가 묻는 창을 닫거나 취소하면 이 파이썬이 '막음'으로 적힌다. 막음은 허용보다 앞서므로 그것부터 지우고, 같은 네트워크과 Tailscale 에서 오는 것만, 이 포트만 연다. 그 밖은 지금처럼 막혀 있다"""
    office, exe = (next((ip for n, ip in places() if not tail(ip)), "192.168.0.0").rsplit(".", 1)[0] + ".0/24"), sys.executable.replace("'", "''")
    return ("Get-NetFirewallApplicationFilter -Program '%s' -ErrorAction SilentlyContinue | Get-NetFirewallRule | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' } | Remove-NetFirewallRule; "
            "New-NetFirewallRule -DisplayName 'BLOCKOUT 스튜디오' -Direction Inbound -Action Allow -Program '%s' -Protocol TCP -LocalPort %d -RemoteAddress %s,100.64.0.0/10 -Profile Any" % (exe, exe, ON["port"] or 8771, office))


def blocked():
    """Windows 방화벽이 다른 컴퓨터에서 오는 것을 막고 있는가: True 막음 · False 열림 · None 모름. 읽기만 한다"""
    if os.name != "nt":
        return None
    port = ON["port"] or 8771
    ask = ("$f = @(Get-NetFirewallApplicationFilter -Program '%s' -ErrorAction SilentlyContinue | Get-NetFirewallRule | Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' }); "
           "if ($f | Where-Object Action -eq 'Block') { 'block' } elseif ($f | Where-Object Action -eq 'Allow' | Get-NetFirewallPortFilter | Where-Object { $_.LocalPort -contains 'Any' -or $_.LocalPort -contains '%d' }) { 'open' } else { 'none' }" % (sys.executable.replace("'", "''"), port))
    try:
        t = subprocess.run(["powershell", "-NoProfile", "-Command", ask], capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL, **link.HIDE).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return True if "block" in t or "none" in t else False if "open" in t else None


def ticket():
    """동료에게 보내는 파일 하나: 두 번 누르면 닿는 주소를 찾아 스튜디오를 연다"""
    return """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>BLOCKOUT 스튜디오 들어가기</title>
<style>body{font:16px/1.7 "Malgun Gothic",sans-serif;background:#0c0e11;color:#e8ebf0;display:grid;place-items:center;height:100vh;margin:0;word-break:keep-all}div{max-width:520px;padding:24px}b{color:#ffb218}a{color:#ffb218}</style></head>
<body><div id="t"><b>BLOCKOUT 스튜디오</b><p>닿는 주소를 찾고 있습니다…</p></div><script>
const L = %s;
(async () => {
  for (let i = 0; i < 3; i++) {
    const hit = await Promise.any(L.map(async x => { const c = new AbortController(); setTimeout(() => c.abort(), 4000); await fetch(new URL('/ping', x.url), {mode: 'no-cors', signal: c.signal}); return x; })).catch(() => null);
    if (hit) return location.replace(hit.url);
  }
  document.getElementById('t').innerHTML = '<b>스튜디오에 닿지 않습니다</b><p>같은 네트워크에 연결하거나, 밖이라면 <a href="https://tailscale.com/download">Tailscale</a> 을 켜고 초대받은 계정으로 로그인한 뒤 이 파일을 다시 열어 주세요. 스튜디오를 켜 둔 컴퓨터가 꺼져 있어도 열리지 않습니다.</p>';
})();
</script></body></html>
""" % json.dumps(links(), ensure_ascii=False).replace("<", "\\u003c")
