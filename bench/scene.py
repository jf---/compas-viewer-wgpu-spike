"""The one scene every backend draws: N differently sized COMPAS boxes, faces and edges.

The scene always fills the same area, whatever N is, so fill rate stays constant
and only the object count changes.
"""

from dataclasses import dataclass
from math import ceil
from math import radians
from math import sqrt

import numpy as np

from compas.geometry import Box

EXTENT = 20.0
DISTANCE = 30.0
FOV = 45.0
PITCH = radians(45)
NEAR, FAR = 0.1, 1000.0
LOGICAL_SIZE = (1280, 800)
ORBIT_STEP = 0.01  # radians per frame


@dataclass
class SceneData:
    boxes: list[Box]
    matrices: np.ndarray  # (n, 4, 4), row-major
    colors: np.ndarray  # (n, 4)


def make_scene(n: int, opacity: float = 1.0) -> SceneData:
    rng = np.random.default_rng(0)
    side = ceil(sqrt(n))
    cell = EXTENT / side
    ij = np.stack(np.divmod(np.arange(n), side), axis=1)
    sizes = rng.uniform(0.4, 0.8, (n, 3)) * cell
    matrices = np.tile(np.eye(4), (n, 1, 1))
    matrices[:, :2, 3] = (ij + 0.5) * cell - EXTENT / 2
    colors = np.ones((n, 4), np.float32)
    colors[:, :3] = rng.uniform(0.2, 0.9, (n, 3))
    colors[:, 3] = opacity
    return SceneData([Box(*map(float, s)) for s in sizes], matrices, colors)


def box_arrays(box: Box) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return vertices, triangles and edges."""
    vertices, faces = box.to_polygonal_surface().to_vertices_and_faces()
    triangles = [t for a, b, c, d in faces for t in ((a, b, c), (a, c, d))]
    edges = sorted({tuple(sorted(e)) for f in faces for e in zip(f, f[1:] + f[:1])})
    return np.asarray(vertices, np.float32), np.asarray(triangles, np.uint32), np.asarray(edges, np.uint32)
