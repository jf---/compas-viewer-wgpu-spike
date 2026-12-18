"""Film the Dieste hall from bench/dieste_hall_brg.py being built, brick by brick, with compas_viewer.Instances.

    QT_QPA_PLATFORM=offscreen python bench/dieste_build.py results/dieste/hall.json results/dieste/build

Every brick of a kind lives in one Instances array, so the whole hall is a handful of scene
objects. Each frame switches on the next bricks with `visible[rows] = 1` and `update(rows)`:
the piers course by course, then each vault from both springings up to its crown, the way a
Dieste vault closes over its formwork, then the clerestory glazing. Writes PNG frames and the
time each frame took, including the update; ffmpeg makes the movie.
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
from compas.geometry import Box
from compas.geometry import Cylinder
from compas.geometry import Frame
from compas_viewer import Viewer
from compas_viewer.config import Config
from compas_viewer.scene import Instances

BRICK = {"vault": (0.66, 0.33, 0.22), "pier": (0.60, 0.30, 0.21)}  # fired Uruguayan brick
SIZE = (1600, 900)


def matrix(frame, size=(1.0, 1.0, 1.0)) -> np.ndarray:
    """The 4x4 matrix placing a unit-sized shape at a COMPAS frame, scaled to size."""
    point, xaxis, yaxis = (np.asarray(v, dtype=float) for v in frame)
    xaxis /= np.linalg.norm(xaxis)
    yaxis -= xaxis * (xaxis @ yaxis)
    yaxis /= np.linalg.norm(yaxis)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = xaxis * size[0], yaxis * size[1], np.cross(xaxis, yaxis) * size[2], point
    return m


def look(viewport, eye, target) -> None:
    d = np.subtract(eye, target)
    distance = float(np.linalg.norm(d))
    viewport.camera.target.set(*target, False)
    viewport.camera.rotation.set(float(np.arccos(d[2] / distance)), 0.0, atan2(d[0], -d[1]), False)
    viewport.camera.distance = distance


def main() -> None:
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(source.read_text())
    rng = np.random.default_rng(11)
    span, half = data["parameters"]["span"], data["parameters"]["vaults"] * data["parameters"]["bay"] / 2

    config = Config()
    config.renderer.rendermode = "realistic"
    config.renderer.backgroundcolor = Color(0.95, 0.95, 0.94)
    config.ui.sidebar.show = False
    viewer = Viewer(config=config, _standalone_viewport=True, _viewport_backend="wgpu")

    # One Instances per kind of brick, all hidden; the order below decides when each appears.
    sets = {}
    for kind in ("pier", "vault"):
        bricks = [b for b in data["bricks"] if b["kind"] == kind]
        if kind == "pier":
            order = np.argsort([b["frame"][0][2] for b in bricks], kind="stable")
        else:
            # Vault by vault, each from both springings towards the crown.
            rows = max(b["row"] for b in bricks)
            order = np.lexsort(([min(b["row"], rows - b["row"]) for b in bricks], [b["vault"] for b in bricks]))
        tint = np.clip(np.array(BRICK[kind]) * rng.uniform(0.85, 1.1, (len(bricks), 1)) + rng.normal(0.0, 0.012, (len(bricks), 3)), 0.0, 1.0)
        instances = Instances(Box(*bricks[0]["size"]), [matrix(b["frame"]) for b in bricks], colors=tint, visible=np.zeros(len(bricks)))
        viewer.scene.add(instances)
        sets[kind] = (instances, order)
    # The clerestories, scaled unit boxes: steel mullions and clear glass.
    glazing = data.get("glazing", [])
    glass = np.array([g["kind"] == "glass" for g in glazing])
    colors = np.where(glass[:, None], (0.86, 0.93, 0.98, 0.22), (0.18, 0.19, 0.2, 1.0))
    panes = Instances(Box(1.0), [matrix(g["frame"], g["size"]) for g in glazing], colors=colors, visible=np.zeros(len(glazing)))
    viewer.scene.add(panes)
    def add_beams() -> None:
        """The edge beams and ties go up after the piers: a handful of ordinary scene objects."""
        for support in data["supports"]:
            point, xaxis, yaxis = support["frame"]
            viewer.scene.add(Box(*support["size"], frame=Frame(point, xaxis, yaxis)), facecolor=Color(0.72, 0.71, 0.68), show_lines=False)
        for tie in data["ties"]:
            start, end = np.array(tie["start"]), np.array(tie["end"])
            frame = Frame(((start + end) / 2).tolist(), [0.0, 1.0, 0.0], [0.0, 0.0, 1.0])
            cylinder = Cylinder(tie["radius"], float(np.linalg.norm(end - start)), frame=frame)
            viewer.scene.add(cylinder, facecolor=Color(0.25, 0.26, 0.28), show_lines=False, u=24)

    piers, pier_order = sets["pier"]
    vaults, vault_order = sets["vault"]
    # Seconds of film per phase at 30 fps: piers, beams, each vault, glazing, a held orbit.
    steps = [("pier", 45)] + [("beams", 8)] + [("vault", 8 * 26)] + [("glazing", 20)] + [("hold", 60)]
    total = sum(n for _, n in steps)

    def shoot() -> None:
        try:
            viewport = viewer.renderer
            viewer.state.set("renderer.view", "perspective")
            viewer.state.set("renderer.show_grid", False)
            viewer.ui.window.widget.resize(*SIZE)
            QApplication.processEvents()
            frame_no, times = 0, []
            for phase, count in steps:
                for i in range(count):
                    started = time.perf_counter()
                    t = (i + 1) / count
                    if phase == "pier":
                        stop = round(t * len(pier_order))
                        piers.visible[pier_order[:stop]] = 1
                        piers.update(pier_order[:stop])
                    elif phase == "beams" and i == 0:
                        add_beams()
                        # New scene objects reach the viewport through Qt's event loop.
                        QApplication.processEvents()
                    elif phase == "vault":
                        stop = round(t * len(vault_order))
                        vaults.visible[vault_order[:stop]] = 1
                        vaults.update(vault_order[:stop])
                    elif phase == "glazing":
                        stop = round(t * len(glazing))
                        panes.visible[:stop] = 1
                        panes.update(slice(0, stop))
                    # A slow orbit on the side the clerestories face, rising a little.
                    progress = frame_no / total
                    angle = np.radians(62.0 - 34.0 * progress)
                    radius = 0.95 * float(np.hypot(span * 1.05, half * 1.2))
                    look(viewport, (radius * np.cos(angle), radius * np.sin(angle), 8.0 + 4.0 * progress), (0.0, 0.0, 6.0))
                    viewport.grabFramebuffer().save(str(out / f"frame-{frame_no:04d}.png"))
                    times.append(time.perf_counter() - started)
                    frame_no += 1
            stats = {
                "frames": frame_no,
                "bricks": len(data["bricks"]),
                "glazing": len(glazing),
                "median_ms_update_render_save": round(1000 * float(np.median(times)), 1),
                "frame_size": list(SIZE),
            }
            (out / "build.json").write_text(json.dumps(stats, indent=2))
            print(json.dumps(stats), flush=True)
        finally:
            viewer.ui.window.widget.close()

    QTimer.singleShot(500, shoot)
    viewer.show()


if __name__ == "__main__":
    main()
