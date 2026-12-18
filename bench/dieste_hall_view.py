"""Show the Gaussian vault hall from bench/dieste_hall_brg.py in compas_viewer's wgpu viewport.

    QT_QPA_PLATFORM=offscreen COMPAS_VIEWER_WGPU_PRESENT=bitmap python bench/dieste_hall_view.py results/dieste/hall.json results/dieste
    python bench/dieste_hall_view.py results/dieste/hall.json results/dieste --live     # a window to walk around in

Every brick is a COMPAS scene object, and so is every mullion and pane of the clerestories.
Writes the hall from outside in each look, a large realistic view from inside along the waves,
and the time a realistic frame takes.
"""

import json
import sys
import time
from math import atan2
from pathlib import Path

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from compas.colors import Color
from compas.datastructures import Mesh
from compas.geometry import Box
from compas.geometry import Cylinder
from compas.geometry import Frame
from compas_viewer import Viewer
from compas_viewer.config import Config

BRICK = {"vault": (0.66, 0.33, 0.22), "pier": (0.60, 0.30, 0.21)}  # fired Uruguayan brick


def grid_mesh(grid: np.ndarray) -> Mesh:
    rows, cols, _ = grid.shape
    index = np.arange(rows * cols).reshape(rows, cols)
    quads = np.stack((index[:-1, :-1], index[1:, :-1], index[1:, 1:], index[:-1, 1:]), axis=-1).reshape(-1, 4)
    return Mesh.from_vertices_and_faces(grid.reshape(-1, 3).tolist(), quads.tolist())


def look(viewport, eye: tuple[float, float, float], target: tuple[float, float, float]) -> None:
    """Point the viewer's camera from eye at target."""
    d = np.subtract(eye, target)
    distance = float(np.linalg.norm(d))
    pitch = float(np.arccos(d[2] / distance))
    yaw = atan2(d[0], -d[1])
    viewport.camera.target.set(*target, False)
    viewport.camera.rotation.set(pitch, 0.0, yaw, False)
    viewport.camera.distance = distance


def main() -> None:
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(source.read_text())
    rng = np.random.default_rng(11)

    config = Config()
    config.renderer.rendermode = "realistic"
    config.renderer.backgroundcolor = Color(0.95, 0.95, 0.94)
    config.ui.sidebar.show = False
    viewer = Viewer(config=config, _standalone_viewport=True, _viewport_backend="wgpu")

    started = time.perf_counter()
    for brick in data["bricks"]:
        point, xaxis, yaxis = brick["frame"]
        base = np.array(BRICK[brick["kind"]])
        tint = np.clip(base * rng.uniform(0.85, 1.1) + rng.normal(0.0, 0.012, 3), 0.0, 1.0)
        viewer.scene.add(Box(*brick["size"], frame=Frame(point, xaxis, yaxis)), facecolor=Color(*tint), show_lines=False)
    for support in data["supports"]:
        point, xaxis, yaxis = support["frame"]
        viewer.scene.add(Box(*support["size"], frame=Frame(point, xaxis, yaxis)), facecolor=Color(0.72, 0.71, 0.68), show_lines=False)
    for tie in data["ties"]:
        start, end = np.array(tie["start"]), np.array(tie["end"])
        axis = end - start
        # A cylinder's axis is its frame's z axis, here along the span.
        frame = Frame(((start + end) / 2).tolist(), [0.0, 1.0, 0.0], [0.0, 0.0, 1.0])
        viewer.scene.add(Cylinder(tie["radius"], float(np.linalg.norm(axis)), frame=frame), facecolor=Color(0.25, 0.26, 0.28), show_lines=False, u=24)
    for bed in data["mortar"]:
        viewer.scene.add(grid_mesh(np.asarray(bed["grid"])), facecolor=Color(0.78, 0.76, 0.72), show_edges=False)
    # The clerestories: steel mullions and clear glass, which lets the daylight through.
    for piece in data.get("glazing", []):
        point, xaxis, yaxis = piece["frame"]
        box = Box(*piece["size"], frame=Frame(point, xaxis, yaxis))
        if piece["kind"] == "glass":
            viewer.scene.add(box, facecolor=Color(0.86, 0.93, 0.98), opacity=0.22, show_lines=False)
        else:
            viewer.scene.add(box, facecolor=Color(0.18, 0.19, 0.2), show_lines=False)
    print(f"{len(data['bricks'])} bricks added in {time.perf_counter() - started:.1f} s", flush=True)

    half = data["parameters"]["vaults"] * data["parameters"]["bay"] / 2
    span = data["parameters"]["span"]

    def resize(width: int, height: int) -> None:
        viewer.ui.window.widget.resize(width, height)
        QApplication.processEvents()

    def shoot() -> None:
        try:
            viewport = viewer.renderer
            viewer.state.set("renderer.view", "perspective")
            viewer.state.set("renderer.show_grid", False)
            resize(1800, 1100)
            # From the side the clerestories face, low enough to read each glazed step.
            look(viewport, (span * 1.05, half * 1.2, 9.0), (0.0, 0.0, 8.0))
            for mode in ("lighted", "pygfx", "realistic"):
                viewer.state.set("renderer.rendermode", mode)
                viewport.grabFramebuffer().save(str(out / f"dieste-{mode}.png"))
            times = []
            for _ in range(10):
                start = time.perf_counter()
                viewport.grabFramebuffer()
                times.append(time.perf_counter() - start)
            resize(2600, 1600)
            viewport.grabFramebuffer().save(str(out / "dieste-hero.png"))
            # Inside, along the waves, from eye height.
            look(viewport, (-span * 0.42, -half * 0.35, 1.7), (span * 0.2, half * 0.1, 7.2))
            viewport.grabFramebuffer().save(str(out / "dieste-inside.png"))
            stats = {
                "bricks": len(data["bricks"]),
                "checks": data["checks"],
                "realistic_frame_ms_with_download": round(1000 * float(np.median(times)), 1),
                "frame_size": [1800, 1100],
            }
            (out / "dieste.json").write_text(json.dumps(stats, indent=2))
            print(json.dumps(stats), flush=True)
        finally:
            viewer.ui.window.widget.close()

    def live() -> None:
        viewport = viewer.renderer
        viewer.state.set("renderer.view", "perspective")
        viewer.state.set("renderer.show_grid", False)
        look(viewport, (-span * 0.42, -half * 0.35, 1.7), (span * 0.2, half * 0.1, 7.2))

    QTimer.singleShot(500 if "--live" in sys.argv else 1500, live if "--live" in sys.argv else shoot)
    viewer.show()


if __name__ == "__main__":
    main()
