"""Probe rendercanvas's Qt widget presenting to screen, with a Qt overlay above it.

Answers: does a translucent sibling widget still show above a native wgpu
surface, how long does a frame take, and does the process exit cleanly.
"""

import subprocess
import sys
import time

import numpy as np
import pygfx as gfx
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QStackedLayout, QWidget
from rendercanvas.qt import QRenderWidget

METHOD = sys.argv[1] if len(sys.argv) > 1 else "screen"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/screen_probe.png"


class Overlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(QColor(255, 0, 0))
        p.drawRect(QRect(40, 40, 300, 120))
        p.fillRect(QRect(60, 60, 80, 80), QColor(255, 0, 0, 128))
        p.drawText(160, 110, "OVERLAY")
        p.end()


app = QApplication([])
window = QWidget()
window.resize(1000, 700)
layout = QStackedLayout(window)
layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
canvas = QRenderWidget(present_method=METHOD, update_mode="continuous", max_fps=1000, vsync=True)
overlay = Overlay()
layout.addWidget(canvas)
layout.addWidget(overlay)
layout.setCurrentWidget(overlay)

renderer = gfx.WgpuRenderer(canvas)
scene = gfx.Scene()
scene.add(gfx.Background.from_color("#203040"))
geo = gfx.box_geometry(1, 1, 1)
mat = gfx.MeshPhongMaterial(color="#4a9")
n = 30
for i in range(n):
    for j in range(n):
        m = gfx.Mesh(geo, mat)
        m.local.position = (i * 1.5 - n * 0.75, j * 1.5 - n * 0.75, 0)
        scene.add(m)
scene.add(gfx.AmbientLight(), gfx.DirectionalLight())
camera = gfx.PerspectiveCamera(50)
camera.show_object(scene)

stamps = []


def draw():
    scene.local.euler_z = time.perf_counter() * 0.5
    renderer.render(scene, camera)
    stamps.append(time.perf_counter())


canvas.request_draw(draw)
window.show()


def capture():
    g = window.geometry()
    top = window.mapToGlobal(window.rect().topLeft())
    subprocess.run(["screencapture", "-x", "-R", f"{top.x()},{top.y()},{g.width()},{g.height()}", OUT], check=False)
    s = np.array(stamps)
    s = s[s > s[-1] - 3.0]
    d = np.diff(s) * 1000
    print(f"method={METHOD} frames={len(s)} median_ms={np.median(d):.2f} p95_ms={np.percentile(d, 95):.2f}", flush=True)
    window.close()
    QTimer.singleShot(200, app.quit)


QTimer.singleShot(5000, capture)
app.exec()
print("exited cleanly", flush=True)
