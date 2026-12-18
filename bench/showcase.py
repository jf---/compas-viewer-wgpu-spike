"""A brick groin vault in compas_viewer's wgpu viewport, in its three looks.

    QT_QPA_PLATFORM=offscreen COMPAS_VIEWER_WGPU_PRESENT=bitmap python bench/showcase.py results/showcase

Two semicircular barrel vaults cross; where each one is the higher, its bricks are laid in
running bond along its axis. Every brick is a COMPAS scene object. Four BRep nodes, cut with
compas_occ when it is installed, sit at the springing points. Writes one image per look,
a large realistic image without the grid, and the time a realistic frame takes.
"""

import json
import sys
import time
from math import cos
from math import pi
from math import sin
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from compas.colors import Color
from compas.geometry import Box
from compas.geometry import Frame
from compas_viewer import Viewer
from compas_viewer.config import Config

if TYPE_CHECKING:
    from compas.datastructures import Mesh

RADIUS = 4.0  # half the span, in meters
BRICK = (0.23, 0.11, 0.065)  # length, width, thickness
JOINT = 0.01


def vault_bricks() -> list[Frame]:
    """Frames of the bricks of a groin vault on a square plan, centered on the origin."""
    length, width, thickness = BRICK
    course = width + JOINT
    frames = []
    for axis in (0, 1):
        angles = np.arange(-pi / 2 + course / (2 * RADIUS), pi / 2, course / RADIUS)
        for row, theta in enumerate(angles):
            across = RADIUS * sin(theta)
            offset = 0.5 * (length + JOINT) * (row % 2)
            for along in np.arange(-RADIUS + offset, RADIUS, length + JOINT):
                center = along + length / 2
                # Each barrel keeps the bricks where it is the higher of the two.
                if abs(across) > abs(center) or abs(center) > RADIUS:
                    continue
                normal = np.array([0.0, sin(theta), cos(theta)])
                position = np.array([center, across, RADIUS * cos(theta)]) + normal * thickness / 2
                xaxis, yaxis = np.array([1.0, 0.0, 0.0]), np.array([0.0, cos(theta), -sin(theta)])
                if axis == 1:
                    swap = [1, 0, 2]
                    position, xaxis, yaxis = position[swap], xaxis[swap], yaxis[swap]
                frames.append(Frame(position.tolist(), xaxis.tolist(), yaxis.tolist()))
    return frames


def mortar_bed(resolution: int = 160) -> "Mesh":
    """The groin vault's surface inside the brick layer, which shows in the joints and stops light leaking."""
    from compas.datastructures import Mesh

    # Stop short of the last bricks, so the bed does not show at the arches.
    inset = 1.0 - BRICK[0] / RADIUS
    t = np.linspace(-inset, inset, resolution)
    u, v = np.meshgrid(t, t, indexing="ij")
    radius = RADIUS + 0.8 * BRICK[2]
    height = radius * np.sqrt(np.clip(np.maximum(1 - u**2, 1 - v**2), 0.0, 1.0))
    vertices = np.stack((RADIUS * u, RADIUS * v, height), axis=-1).reshape(-1, 3)
    index = np.arange(resolution * resolution).reshape(resolution, resolution)
    quads = np.stack((index[:-1, :-1], index[1:, :-1], index[1:, 1:], index[:-1, 1:]), axis=-1).reshape(-1, 4)
    return Mesh.from_vertices_and_faces(vertices.tolist(), quads.tolist())


def brep_nodes() -> list:
    """A cut steel node at each springing point, if compas_occ is installed."""
    try:
        from compas.geometry import Brep
        from compas.geometry import Cylinder

        nodes = []
        for x, y in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            center = [x * RADIUS, y * RADIUS, 0.25]
            block = Brep.from_box(Box(0.8, 0.8, 0.5, Frame(center)))
            hole = Brep.from_cylinder(Cylinder(0.22, 1.0, Frame(center, [1, 0, 0], [0, 1, 0])))
            nodes.append(block - hole)
        return nodes
    except Exception as error:  # compas_occ is optional
        print("no BRep nodes:", type(error).__name__, flush=True)
        return []


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "showcase")
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    config = Config()
    config.renderer.rendermode = "realistic"
    config.renderer.backgroundcolor = Color(0.96, 0.96, 0.95)
    config.ui.sidebar.show = False
    viewer = Viewer(config=config, _standalone_viewport=True, _viewport_backend="wgpu")

    started = time.perf_counter()
    frames = vault_bricks()
    terracotta = np.array([0.60, 0.33, 0.24])
    for frame in frames:
        tint = np.clip(terracotta * rng.uniform(0.80, 1.10) + rng.normal(0, 0.015, 3), 0, 1)
        viewer.scene.add(Box(*BRICK, frame), facecolor=Color(*tint), show_lines=False)
    viewer.scene.add(mortar_bed(), facecolor=Color(0.62, 0.59, 0.55), show_edges=False)
    for node in brep_nodes():
        viewer.scene.add(node, facecolor=Color(0.55, 0.57, 0.6))
    print(f"{len(frames)} bricks added in {time.perf_counter() - started:.1f} s", flush=True)

    def shoot() -> None:
        try:
            viewer.ui.window.widget.resize(1800, 1100)
            QApplication.processEvents()
            viewport = viewer.renderer
            viewer.state.set("renderer.view", "perspective")
            viewport.camera.target.set(0.0, 0.0, 1.9, False)
            viewport.camera.rotation.set(1.3, 0.0, -0.6, False)
            viewport.camera.distance = 11.0
            for mode in ("lighted", "pygfx", "realistic"):
                viewer.state.set("renderer.rendermode", mode)
                viewport.grabFramebuffer().save(str(out / f"showcase-{mode}.png"))
            viewer.state.set("renderer.show_grid", False)
            viewport.grabFramebuffer()  # warm up
            times = []
            for _ in range(10):
                start = time.perf_counter()
                viewport.grabFramebuffer()
                times.append(time.perf_counter() - start)
            viewer.ui.window.widget.resize(2600, 1600)
            QApplication.processEvents()
            viewport.grabFramebuffer().save(str(out / "showcase-hero.png"))
            stats = {"bricks": len(frames), "realistic_frame_ms_with_download": round(1000 * float(np.median(times)), 1), "size": [viewport.width(), viewport.height()]}
            (out / "showcase.json").write_text(json.dumps(stats, indent=2))
            print(json.dumps(stats), flush=True)
        finally:
            viewer.ui.window.widget.close()

    QTimer.singleShot(1500, shoot)
    viewer.show()


if __name__ == "__main__":
    main()
