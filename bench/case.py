"""Run one backend on one scene in this process and write the result as JSON."""

import argparse
import json
import time
from pathlib import Path

import harness
import numpy as np
import scene as sc


def project(points: np.ndarray) -> np.ndarray:
    """World points to logical pixels, for the camera at angle 0."""
    c, s = np.cos(sc.PITCH), np.sin(sc.PITCH)
    view = np.array([[1, 0, 0, 0], [0, c, s, 0], [0, -s, c, -sc.DISTANCE], [0, 0, 0, 1]])
    p = np.c_[points, np.ones(len(points))] @ view.T
    f = 1 / np.tan(np.radians(sc.FOV) / 2)
    w, h = sc.LOGICAL_SIZE
    return np.c_[w / 2 + f * p[:, 0] / -p[:, 2] * h / 2, h / 2 - f * p[:, 1] / -p[:, 2] * h / 2]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", choices=["gl", "gl-fixed", "pygfx-naive", "pygfx-batched"])
    parser.add_argument("n", type=int)
    parser.add_argument("--opacity", type=float, default=1.0)
    parser.add_argument("--pixel-ratio", type=float, default=1.0)
    parser.add_argument("--budget", type=float, default=3.0)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    harness.guard_memory()

    data = sc.make_scene(args.n, args.opacity)
    t0 = time.perf_counter()
    if args.backend.startswith("gl"):
        from gl_backend import GLBackend

        backend = GLBackend(data, fix_settings=args.backend == "gl-fixed")
    else:
        import pygfx_backend

        cls = pygfx_backend.NaiveBackend if args.backend == "pygfx-naive" else pygfx_backend.BatchedBackend
        backend = cls(data, args.pixel_ratio)
    setup = time.perf_counter() - t0

    # Correctness: picking the center of a box must return that box.
    backend.draw(0.0)
    backend.finish()
    probe = np.unique(np.linspace(0, args.n - 1, 9).astype(int))
    centers = data.matrices[probe, :3, 3] + [[0, 0, data.boxes[i].zsize / 2] for i in probe]
    pixels = project(centers)
    picked = [backend.pick(*p) for p in pixels]
    result = {
        "backend": args.backend,
        "n": args.n,
        "opacity": args.opacity,
        "setup_s": setup,
        "picked_correctly": f"{sum(a == b for a, b in zip(picked, probe))}/{len(probe)}",
        "info": backend.info,
    }
    if args.image:
        from PIL import Image

        backend.draw(0.0)
        Image.fromarray(backend.image()).save(args.image)
    result |= harness.measure(backend, data.matrices, sc.ORBIT_STEP, tuple(pixels[len(pixels) // 2]), args.budget, interact=args.opacity == 1)
    args.out.write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
