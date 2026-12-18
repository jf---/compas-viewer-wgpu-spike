"""Render a boolean BRep on the wgpu viewport with its edges and vertices, and pick it.

    QT_QPA_PLATFORM=offscreen COMPAS_VIEWER_WGPU_PRESENT=bitmap python bench/brep_check.py results/brep/brep-boolean.png
"""

import sys

from PySide6.QtCore import QTimer

from compas.colors import Color
from compas.geometry import Box, Brep, Cylinder, Frame
from compas_viewer import Viewer
from compas_viewer.config import Config

out = sys.argv[1] if len(sys.argv) > 1 else "brep-boolean.png"
config = Config()
config.renderer.rendermode = "lighted"
config.renderer.view = "perspective"
viewer = Viewer(config=config, _standalone_viewport=True, _viewport_backend="wgpu")
box = Brep.from_box(Box(2, 2, 2, Frame([0, 0, 1], [1, 0, 0], [0, 1, 0])))
hole = Brep.from_cylinder(Cylinder(0.6, 3, Frame([0, 0, 1], [1, 0, 0], [0, 0, 1])))
part = viewer.scene.add(box - hole, facecolor=Color.from_hex("#c8d2dc"), linecolor=Color.black())
display = viewer._scene_display
topology = display.brep_topology_visibility(part)
topology.show_edges = True
topology.show_vertices = True
failures = []


def check() -> None:
    try:
        viewport = viewer.renderer
        viewer.state.set("renderer.view", "perspective")
        viewport.zoom_extents()
        viewport.grabFramebuffer().save(out)
        drawing = display._drawings[part.guid]
        lines = 0 if drawing._lines_data is None else len(drawing._lines_data[2])
        faces = 0 if drawing._frontfaces_data is None else len(drawing._frontfaces_data[2])
        w, h = viewport.width(), viewport.height()
        hits = [display.pick(round(w * fx), round(h * fy)) for fx in (0.3, 0.5, 0.7) for fy in (0.3, 0.5, 0.7)]
        hit = part if part in hits else None
        print(f"faces={faces} edge_segments={lines} show_edges={drawing.show_lines} show_vertices={drawing.show_points} picked={hit is part}", flush=True)
        if not (faces and lines and drawing.show_lines and hit is part):
            failures.append("check")
    finally:
        viewer.ui.window.widget.close()


QTimer.singleShot(2500, check)
viewer.show()
print("FAILED" if failures else "OK", flush=True)
