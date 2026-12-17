"""Run every backend on every scene, each in a fresh process, and store the results.

    pixi run bench            # full run, about 20 minutes
    pixi run bench --quick    # 100 and 1000 objects, once
"""

import argparse
import json
import platform
import subprocess
import sys
import tempfile
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKENDS = ["gl", "gl-fixed", "pygfx-naive", "pygfx-batched"]


def run_case(backend: str, n: int, opacity: float, pixel_ratio: float, budget: float, image: Path | None) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "result.json"
        command = [sys.executable, str(ROOT / "bench/case.py"), backend, str(n), "--opacity", str(opacity)]
        command += ["--pixel-ratio", str(pixel_ratio), "--budget", str(budget), "--out", str(out)]
        if image:
            command += ["--image", str(image)]
        try:
            process = subprocess.run(command, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            return {"backend": backend, "n": n, "opacity": opacity, "error": "timed out after 600 s"}
        if out.exists():
            return json.loads(out.read_text())
        return {"backend": backend, "n": n, "opacity": opacity, "error": process.stderr.strip()[-800:]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--budget", type=float, default=2.0)
    args = parser.parse_args()
    counts = [100, 1000] if args.quick else [100, 1000, 10000]
    repeats = 1 if args.quick else 3
    results = ROOT / "results"
    images = results / "images"
    images.mkdir(parents=True, exist_ok=True)

    runs = []
    pixel_ratio = None
    for repeat in range(repeats):
        for opacity in (1.0, 0.5):
            for n in counts:
                for backend in BACKENDS:
                    image = images / f"{backend}-{n}-{'opaque' if opacity == 1 else 'translucent'}.png" if repeat == 0 else None
                    # OpenGL runs first and decides the resolution for everyone.
                    case = run_case(backend, n, opacity, pixel_ratio or 1.0, args.budget, image)
                    if pixel_ratio is None and "info" in case:
                        pixel_ratio = case["info"]["pixel_ratio"]
                    case["repeat"] = repeat
                    runs.append(case)
                    orbit = case.get("orbit", {}).get("median")
                    print(repeat, opacity, n, backend, case.get("error") or f"{orbit:.2f} ms", case.get("picked_correctly"), flush=True)

    environment = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("compas", "compas_viewer", "pygfx", "wgpu", "PySide6", "PyOpenGL", "numpy")},
    }
    (results / "results.json").write_text(json.dumps({"environment": environment, "runs": runs}, indent=1))


if __name__ == "__main__":
    main()
