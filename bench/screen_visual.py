"""Check what the wgpu viewport presents to the screen, with Qt widgets drawn on top.

    python bench/screen_visual.py results/screen-visual.png

Opens one viewer window without taking focus, selects a box, draws the selection
rectangle, captures the window from the screen and closes it.
"""

import subprocess
import sys

from PySide6.QtCore import QPoint, QRect, Qt, QTimer

from compas.colors import Color
from compas.geometry import Box, Frame
from compas_viewer import Viewer

out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/screen-visual.png"
viewer = Viewer(_standalone_viewport=True, _viewport_backend="wgpu")
red = viewer.scene.add(Box(2, 2, 2), facecolor=Color.red())
viewer.scene.add(Box(1.5, 1.5, 3, frame=Frame([-3, 0, 1.5])), facecolor=Color.cyan(), opacity=0.5)
viewer.scene.add(Box(1, 1, 1, frame=Frame([3, 0, 0.5])), facecolor=Color.green())
window = viewer.ui.window.widget
window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
viewport = viewer.renderer


def capture() -> None:
    viewer.state.selection.replace((red,))
    viewport._selection_box.setGeometry(QRect(QPoint(60, 60), QPoint(360, 260)))
    viewport._selection_box.show()
    viewport.update()
    QTimer.singleShot(600, shoot)


def shoot() -> None:
    top = viewport.mapToGlobal(QPoint(0, 0))
    subprocess.run(["screencapture", "-x", "-o", "-R", f"{top.x()},{top.y()},{viewport.width()},{viewport.height()}", out], check=False)
    print("captured", out, flush=True)
    window.close()


QTimer.singleShot(2500, capture)
viewer.show()
