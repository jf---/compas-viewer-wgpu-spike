import sys, time, numpy as np
from compas.geometry import Box
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from compas_viewer import Viewer
from compas_viewer.scene import Instances
N = int(sys.argv[1]); mode = sys.argv[2] if len(sys.argv) > 2 else "shaded"
viewer = Viewer(_standalone_viewport=True, _viewport_backend="wgpu")
k = int(round(N ** (1/3))) + 1
g = np.indices((k, k, k)).reshape(3, -1).T[:N].astype(np.float32)
M = np.tile(np.eye(4, dtype=np.float32), (N, 1, 1)); M[:, :3, 3] = g * np.array([0.24, 0.12, 0.06]) 
t0 = time.perf_counter()
inst = Instances(Box(0.22, 0.105, 0.05), M, colors=np.random.default_rng(1).uniform(0.55, 0.8, (N, 3)) * [1, 0.6, 0.45])
t1 = time.perf_counter(); viewer.scene.add(inst); t2 = time.perf_counter()
def go():
    try:
        vp = viewer.renderer; vp.rendermode = mode
        viewer.state.set("renderer.view", "perspective")
        t3 = time.perf_counter(); vp.grabFramebuffer(); t4 = time.perf_counter()
        ts = []
        for _ in range(3):
            a = time.perf_counter(); vp.grabFramebuffer(); ts.append(time.perf_counter() - a)
        vp.grabFramebuffer().save(f"/tmp/big_{mode}.png")
        rows = np.arange(0, N, 7); inst.visible[rows] = 0
        a = time.perf_counter(); inst.update(rows); vp.grabFramebuffer(); upd = time.perf_counter() - a
        print(f"N={N} instances {t1-t0:.3f}s add {t2-t1:.3f}s first frame {t4-t3:.2f}s frames {min(ts)*1e3:.0f}ms update+frame {upd*1e3:.0f}ms")
    finally:
        viewer.ui.window.widget.close()
QTimer.singleShot(500, go)
t5 = time.perf_counter(); viewer.show()
