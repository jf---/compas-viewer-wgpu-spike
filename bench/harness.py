"""Timing loop shared by all backends, so they are measured by the same code."""

import os
import resource
import sys
import threading
import time
from typing import Protocol

import numpy as np
import psutil

MEMORY_LIMIT = 10 * 1024**3


def guard_memory() -> None:
    """Kill this process once it holds more than 10 GB."""
    process = psutil.Process()

    def watch() -> None:
        while True:
            if process.memory_info().rss > MEMORY_LIMIT:
                os.write(2, b"memory limit of 10 GB exceeded, stopping\n")
                os._exit(99)
            time.sleep(0.25)

    threading.Thread(target=watch, daemon=True).start()


class Backend(Protocol):
    def draw(self, angle: float) -> None: ...
    def finish(self) -> None: ...
    def move(self, indices: np.ndarray, matrices: np.ndarray) -> None: ...
    def pick(self, x: float, y: float) -> int | None: ...


def _summary(samples: list[float]) -> dict[str, float]:
    ms = np.asarray(samples) * 1000
    return {"median": float(np.median(ms)), "p95": float(np.percentile(ms, 95)), "samples": len(ms)}


def _sample(action, budget: float, minimum: int = 10, maximum: int = 300) -> list:
    """Repeat `action(i)` for `budget` seconds, after 5 discarded warm-up calls."""
    for i in range(5):
        action(i)
    out = []
    end = time.perf_counter() + budget
    while len(out) < minimum or (time.perf_counter() < end and len(out) < maximum):
        out.append(action(5 + len(out)))
    return out


def measure(backend: Backend, matrices: np.ndarray, step: float, pixel: tuple[float, float], budget: float, interact: bool) -> dict:
    """Time orbiting, moving objects and picking. Every time includes the GPU finishing."""
    n = len(matrices)

    def orbit(i: int) -> tuple[float, float]:
        t0 = time.perf_counter()
        backend.draw(i * step)
        t1 = time.perf_counter()
        backend.finish()
        return t1 - t0, time.perf_counter() - t0

    frames = _sample(orbit, budget)
    result = {"orbit_cpu": _summary([f[0] for f in frames]), "orbit": _summary([f[1] for f in frames])}
    if interact:

        def mover(indices: np.ndarray):
            def move(i: int) -> float:
                moved = matrices[indices].copy()
                moved[:, 2, 3] = 0.1 * (i % 2)
                t0 = time.perf_counter()
                backend.move(indices, moved)
                backend.draw(0.0)
                backend.finish()
                return time.perf_counter() - t0

            return move

        result["move_one"] = _summary(_sample(mover(np.array([n // 2])), budget))
        result["move_all"] = _summary(_sample(mover(np.arange(n)), budget))
        backend.move(np.arange(n), matrices)
        backend.draw(0.0)
        backend.finish()

        def pick(i: int) -> float:
            t0 = time.perf_counter()
            backend.pick(*pixel)
            return time.perf_counter() - t0

        result["pick"] = _summary(_sample(pick, budget))
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result["peak_rss_mb"] = peak / (1024**2 if sys.platform == "darwin" else 1024)
    return result
