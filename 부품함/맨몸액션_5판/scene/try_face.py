import bpy, sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bl import *
import importlib
D = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../out/face_try.npz"))
names = sys.argv[sys.argv.index("--") + 2].split(","); out = sys.argv[sys.argv.index("--") + 1]
wipe(); world(0.05)
E = np.array([0.0705, 0.0315, 0.0])
for i, k in enumerate(names):
    for row, yaw in enumerate((-20, 42)):
        a = np.radians(-90 - yaw)
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        at = np.array([i * 0.26, 0, -row * 0.30])
        o = mesh("f%d%d" % (i, row), D[k] @ R.T + at, D["F"], D["tone"])
        for s in (1, -1):
            e = eyeball("e", 0.0126); e.rotation_euler = (0, 0, a - 0.0 * s); e.location = R @ (E * (1, s, 1)) + at
n = len(names)
light("key", "AREA", (-1.2, -1.2, 1.1), ((n - 1) * 0.13, 0, -0.1), 26, 0.8)
light("rim", "AREA", (1.8, 0.9, 0.6), ((n - 1) * 0.13, 0, -0.1), 30, 0.6)
light("fill", "AREA", (0.9, -2.0, -0.2), ((n - 1) * 0.13, 0, -0.1), 7, 1.5)
c = camera("c", 85); aim(c, ((n - 1) * 0.13, -2.9 * n / 4 - 0.0, -0.15), ((n - 1) * 0.13, 0, -0.15)); bpy.context.scene.camera = c
bpy.context.scene.view_settings.view_transform = "AgX"
picture(out, 1440, 900 if n > 2 else 1100, 16)
