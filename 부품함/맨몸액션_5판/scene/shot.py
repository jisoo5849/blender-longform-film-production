# -*- coding: utf-8 -*-
"""카메라 한 번의 샷(끊지 않음). 멀리서 → 팔을 뒤로 당기는 두 사람에게 다가가 머물고 → 뻗는 주먹을 따라 얼굴까지 함께 들어가고 → 눌리는 동안 화면이 꽉 찰 때까지 다가가고 → 주먹이 앞을 지나가면 튕겨 나온다"""
import numpy as np
from common import HIT, Track, ease, noise, story, unit
from moves import headc

H0 = headc("B", 0.0)[:3, 3]
WIDE = Track([(0.0, (0.95, -4.75, 1.18)), (0.55, (0.60, -4.70, 1.02)), (1.15, (0.18, -4.45, 0.98)), (1.6, (0.02, -4.35, 1.00))], False)
WLOOK = Track([(0.0, (0.05, 0.0, 1.04)), (0.6, (0.0, 0.0, 0.98)), (1.15, (0.06, 0.0, 1.05)), (1.6, (0.10, 0.0, 1.10))], False)
TO2 = (0.56, 1.20)                                                # 두 사람에게 다가가는 때
MID = Track([(0.0, (-0.10, 0.00, 1.13)), (1.0, (-0.22, 0.00, 1.18)), (1.5, (-0.22, -0.01, 1.22)), (2.2, (0.0, -0.04, 1.30))], False)      # 두 사람 가운데(눈길)
MIDCAM = Track([(0.0, (3.05, 258.0, 1.04)), (1.0, (2.95, 255.0, 1.10)), (1.62, (2.50, 251.0, 1.20)), (2.2, (2.2, 250.0, 1.28))], False)      # 거기서 잰 카메라의 거리(m)·방향(도)·높이
IN = (1.56, 2.44)                                                 # 주먹을 따라 얼굴로 들어가는 때
OUT = (4.31, 4.92)                                                # 튕겨 나오는 때
AZ, NEAR = 252.0, Track([(1.65, 0.96), (2.86, 0.80), (3.10, 0.76), (3.42, 0.625), (3.80, 0.605), (4.30, 0.66), (5.0, 0.75)])      # 얼굴에서 본 카메라의 방향(도)과 거리(m)
BACK, BLOOK = np.array([-0.05, -3.95, 1.05]), np.array([0.66, -0.30, 0.78])
LENS = Track([(0.0, 30.0), (0.60, 30.0), (1.20, 34.0), (1.58, 35.0), (2.44, 46.0), (4.31, 46.0), (4.92, 32.0), (5.0, 32.0)])
ROLL = Track([(0.0, 0.0), (0.7, -0.5), (1.5, -2.0), (2.1, -3.2), (2.86, -3.5), (3.6, -1.0), (4.3, 1.0), (4.6, 3.5), (5.0, 1.0)])
SHIFT = Track([(0.0, 0.34), (1.60, 0.34), (1.85, 0.30), (2.05, 0.215), (2.25, 0.125), (2.45, 0.075), (2.70, 0.052), (2.86, 0.050), (3.45, 0.036), (3.80, 0.030), (4.25, 0.012), (5.0, 0.0)])      # 얼굴을 화면 가운데에서 비켜 두는 거리(주먹이 올 자리)
RISE = Track([(0.0, -0.004), (2.86, -0.006), (3.42, 0.004), (3.80, 0.004), (4.25, -0.030), (5.0, -0.03)])      # 눈길의 높이


FOLLOW = Track([(0.0, 0.50), (0.040, 0.58), (0.085, 0.80), (0.3, 0.85)])      # 밀리는 얼굴을 얼마나 따라가나


def camera(t):
    w = float(story(t))
    H = headc("B", w)
    face = H[:3, :3] @ np.array([0.045, 0.0, -0.020]) + H[:3, 3]
    k, b = float(ease(t, *IN)), float(ease(t, *OUT) ** 0.62 if t > OUT[0] else 0)
    bl = float(ease(t, 4.44, 4.98))                                # 눈길은 얼굴을 조금 더 붙잡고 있다가 넘어지는 몸으로
    follow = H0 + (H[:3, 3] - H0) * (1.0 if w < 0 else FOLLOW(w))       # 밀리는 얼굴을 반만 따라간다 → 화면에서도 밀린다
    m = float(ease(t, *TO2))
    dm, am, zm = MIDCAM(t)
    mid = MID(t)
    rel = WIDE(t)[:2] - mid[:2]
    d1, a1 = np.hypot(*rel), np.degrees(np.arctan2(rel[1], rel[0])) % 360
    d1, a1 = np.exp(np.log(d1) * (1 - m) + np.log(dm) * m), np.radians(a1 * (1 - m) + am * m)
    far = np.array([mid[0] + d1 * np.cos(a1), mid[1] + d1 * np.sin(a1), WIDE(t)[2] * (1 - m) + zm * m])      # 얼굴로 뛰어들기 전의 카메라
    farlook = WLOOK(t) * (1 - m) + mid * m
    rel = far - H0
    d0, a0 = np.hypot(rel[0], rel[1]), np.degrees(np.arctan2(rel[1], rel[0])) % 360
    d = np.exp(np.log(d0) * (1 - k) + np.log(NEAR(t)) * k)        # 크기가 고르게 커지도록 비율로 다가간다
    a = np.radians(a0 * (1 - k) + AZ * k)
    z = far[2] * (1 - k) + (follow[2] - 0.035) * k
    base = H0[:2] * (1 - k) + follow[:2] * k
    eye = np.array([base[0] + d * np.cos(a), base[1] + d * np.sin(a), z])
    R = np.array([-np.sin(np.radians(AZ)), np.cos(np.radians(AZ)), 0.0])      # 얼굴 앞에서 본 화면 왼쪽(주먹이 오는 쪽)은 -R
    aimc = (face if w < 0 else (H0 + (face - H[:3, 3])) * (1 - FOLLOW(w)) + face * FOLLOW(w)) - R * 0.0
    aimc = aimc + np.array([-np.sin(np.radians(AZ)), np.cos(np.radians(AZ)), 0]) * -SHIFT(t) + np.array([0, 0, RISE(t)])
    kl = ease(t, IN[0], IN[1] - 0.10)
    look = farlook * (1 - kl) + aimc * kl
    if b > 0:
        eye, look = eye * (1 - b) + BACK * b, (look * (1 - 0.6 * b) + (face + np.array([0, 0, -0.22])) * 0.6 * b) * (1 - bl) + BLOOK * bl
    calm = 1 - 0.85 * k * (1 - b)                                  # 느린 구간에서는 손떨림도 잦아든다
    hit, boom = max(0.0, 1 - (t - HIT) / 0.34) if t >= HIT else 0.0, max(0.0, 1 - (t - 4.34) / 0.66) if t >= 4.34 else 0.0
    s = np.array([noise(t, 1, 1.1), noise(t, 2, 1.0), noise(t, 3, 1.3)]) * 0.016 * calm
    s = s + np.array([noise(t, 4, 5.5), noise(t, 5, 6.0), noise(t, 6, 7.0)]) * 0.005 * hit ** 2 + np.array([noise(t, 4, 3.2), noise(t, 5, 3.6), noise(t, 6, 4.0)]) * 0.030 * boom ** 2
    l2 = np.array([noise(t, 7, 1.0), noise(t, 8, 1.2), noise(t, 9, 0.9)]) * 0.020 * calm + np.array([noise(t, 10, 6.5), 0, noise(t, 11, 7.5)]) * 0.005 * hit ** 2 + np.array([noise(t, 10, 3.4), 0, noise(t, 11, 3.9)]) * 0.055 * boom ** 2
    roll = ROLL(t) + 0.7 * noise(t, 12, 0.8) * calm + 1.6 * noise(t, 13, 3.6) * (0.5 * hit ** 2 + 1.4 * boom ** 2)
    eye, look = eye + s, look + l2
    focus = float(np.linalg.norm(face - eye)) if b < 0.5 and k > 0.5 else float(np.linalg.norm(look - eye))
    return dict(eye=eye, look=look, lens=float(LENS(t)), roll=float(roll), focus=max(focus, 0.2), stop=float(np.interp(k * (1 - b), [0, 1], [5.6, 4.5])))


def matrix(c):
    """카메라의 회전(블렌더: -Z 를 본다, +Y 가 위)"""
    f = unit(c["look"] - c["eye"])
    r = unit(np.cross(f, (0, 0, 1)))
    u = np.cross(r, f)
    a = np.radians(c["roll"])
    r, u = r * np.cos(a) + u * np.sin(a), u * np.cos(a) - r * np.sin(a)
    return np.stack([r, u, -f], axis=1)
