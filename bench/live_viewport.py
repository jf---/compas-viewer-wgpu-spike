"""Time the two opt-in viewports as live Qt widgets: orbit and repaint, until Qt has painted.

    python bench/live_viewport.py            # needs the wgpu-viewport branch of compas_viewer
    python bench/live_viewport.py wgpu       # one backend only

Unlike the other cases, this includes getting the frame into the Qt window.
"""

import json
import subprocess
import sys
import time

import numpy as np

COUNTS = (100, 1000, 10000)
SECONDS = 3.0


def case(backend: str, n: int, opacity: float) -> None:
    import harness
    import scene as sc
    from PySide6.QtCore import QEventLoop
    from PySide6.QtCore import Qt
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtWidgets import QApplication

    from compas.colors import Color
    from compas_viewer.config import Config
    from compas_viewer.renderer._drawing_data import Drawing
    from compas_viewer.renderer._viewport import _viewport_surface_format
    from compas_viewer.state import ViewerState

    harness.guard_memory()
    data = sc.make_scene(n, opacity)
    config = Config()
    config.renderer.rendermode, config.renderer.view, config.renderer.show_grid = "lighted", "perspective", False
    surface = _viewport_surface_format()
    surface.setSwapInterval(0)  # do not wait for the display
    QSurfaceFormat.setDefaultFormat(surface)
    app = QApplication([])
    if backend == "wgpu":
        from compas_viewer.renderer._wgpu_viewport import WgpuViewport as Viewport
    else:
        from compas_viewer.renderer._viewport import Viewport
    viewport = Viewport(state=ViewerState(config), _preview_startup=False)
    if backend == "wgpu":
        viewport._vsync = False  # like OpenGL's swap interval 0: time the frame, not the display

    drawings = []
    from compas.geometry import Transformation

    for box, matrix, color in zip(data.boxes, data.matrices, data.colors):
        vertices, triangles, edges = sc.box_arrays(box)
        face, line = Color(*map(float, color[:3])), Color.black()
        faces = (vertices, [face] * len(vertices), triangles)
        drawing = Drawing(_frontfaces_data=faces, _backfaces_data=(vertices, faces[1], triangles[:, ::-1]), _lines_data=(vertices, [line] * len(vertices), edges))
        drawing.show_lines, drawing.opacity, drawing.transformation = True, float(color[3]), Transformation.from_matrix(matrix.tolist())
        drawings.append(drawing)
    viewport.set_drawings("bench", drawings)
    viewport.resize(*sc.LOGICAL_SIZE)
    viewport.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    # macOS does not paint covered windows, so keep it on top, still without focus.
    viewport.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    viewport.show()
    viewport.camera.target.set(0, 0, 0, False)
    viewport.camera.distance = sc.DISTANCE

    stamps: list[float] = []
    loop = QEventLoop()

    def painted() -> None:
        stamps.append(time.perf_counter())
        viewport.camera.rotation.set(sc.PITCH, 0, 0.01 * len(stamps), False)
        if len(stamps) > 15 and stamps[-1] - stamps[10] > SECONDS:
            loop.quit()
        else:
            QTimer.singleShot(0, viewport.update)

    viewport.frameSwapped.connect(painted)
    QTimer.singleShot(0, viewport.update)
    QTimer.singleShot(120_000, loop.quit)
    loop.exec()
    viewport.frameSwapped.disconnect(painted)
    frames = np.diff(stamps[10:]) * 1000
    print(json.dumps({"backend": backend, "n": n, "opacity": opacity, "ms": float(np.median(frames)), "p95": float(np.percentile(frames, 95)), "frames": len(frames)}), flush=True)
    viewport.close()


def main(backends: tuple[str, ...] = ("opengl", "wgpu")) -> None:
    for opacity in (1.0, 0.5):
        for n in COUNTS:
            for backend in backends:
                result = subprocess.run([sys.executable, __file__, backend, str(n), str(opacity)], capture_output=True, text=True, timeout=400)
                lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
                print(lines[-1] if lines else f"{backend} {n} {opacity} failed: {result.stderr[-400:]}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        case(sys.argv[1], int(sys.argv[2]), float(sys.argv[3]))
    else:
        main(tuple(sys.argv[1:]) or ("opengl", "wgpu"))
