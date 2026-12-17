"""Time one complete wgpu viewport frame, render and download, without a window or display limit."""

import json
import sys
import time

import numpy as np
import scene as sc
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from compas.colors import Color
from compas.geometry import Transformation
from compas_viewer.config import Config
from compas_viewer.renderer._drawing_data import Drawing
from compas_viewer.renderer._wgpu_viewport import WgpuViewport
from compas_viewer.state import ViewerState

app = QApplication([])
screen = app.primaryScreen()
print("display", screen.refreshRate(), "Hz, ratio", screen.devicePixelRatio())
for opacity in (1.0, 0.5):
    for n in (100, 1000, 10000):
        data = sc.make_scene(n, opacity)
        config = Config()
        config.renderer.rendermode, config.renderer.view, config.renderer.show_grid = "lighted", "perspective", False
        viewport = WgpuViewport(state=ViewerState(config), _preview_startup=False)
        viewport.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        drawings = []
        for box, matrix, color in zip(data.boxes, data.matrices, data.colors):
            v, t, e = sc.box_arrays(box)
            face, line = [Color(*map(float, color[:3]))] * len(v), [Color.black()] * len(v)
            d = Drawing(_frontfaces_data=(v, face, t), _backfaces_data=(v, face, t[:, ::-1]), _lines_data=(v, line, e))
            d.show_lines, d.opacity, d.transformation = True, float(color[3]), Transformation.from_matrix(matrix.tolist())
            drawings.append(d)
        viewport.set_drawings("bench", drawings)
        viewport.resize(*sc.LOGICAL_SIZE)
        viewport.show()
        viewport.camera.distance = sc.DISTANCE
        parts = {"frame": [], "sync": [], "render": [], "download": []}
        for i in range(110):
            viewport.camera.rotation.set(sc.PITCH, 0, 0.01 * i, False)
            start = time.perf_counter()
            viewport._render_image()
            parts["frame"].append(time.perf_counter() - start)
            a = time.perf_counter()
            viewport._sync_scene(); viewport._sync_display()
            b = time.perf_counter()
            viewport._renderer.render(viewport._display_root, viewport._gfx_camera)
            viewport._renderer.device.queue.on_submitted_work_done_sync()
            c = time.perf_counter()
            viewport._renderer.snapshot()
            e = time.perf_counter()
            for k, v in (("sync", b - a), ("render", c - b), ("download", e - c)):
                parts[k].append(v)
        print(json.dumps({"n": n, "opacity": opacity, **{k: round(1000 * float(np.median(v[10:])), 2) for k, v in parts.items()}}), flush=True)
        viewport.close()
