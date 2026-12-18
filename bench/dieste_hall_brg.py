"""Design a hall of Gaussian vaults after Eladio Dieste with the Block Research Group's tools.

    python bench/dieste_hall_brg.py results/dieste/hall.json      # in the compas 2 environment

Dieste's Gaussian vaults are single-layer reinforced brick shells. Every strip along the span is
a catenary, so the vault works in compression; the rise of the strips varies across the vault,
so at mid-span the section is a wave, which keeps a 12 cm shell from buckling over a long span.
Across its width each vault is an S that ends higher than it starts, so between one vault and
the next there is a step, glazed as a clerestory. All strips spring from the same straight edge
beams, so the clerestories taper to nothing at the supports and are tallest at mid-span.

1. Form: each strip's catenary is found with force density (compas_fd), as an inverted
   hanging chain under its own weight, for the rise that strip needs.
2. Construction: flat bricks in rows across the hall with continuous joints, where the
   reinforcement goes, staggered along the rows; a mortar bed inside the brick layer; brick piers
   under the valleys, concrete edge beams, and steel ties across the span at springing level.
3. Structure: the bricks of one vault are Blocks of a compas_assembly Assembly, with their
   contact interfaces found by compas_assembly (with the fix from its fix-interfaces-numpy branch).
"""

import json
import sys
import time
from math import pi
from pathlib import Path

import numpy as np
from compas.geometry import Box
from compas.geometry import Frame
from compas_assembly.algorithms import assembly_interfaces_numpy
from compas_assembly.datastructures import Assembly
from compas_assembly.datastructures import Block
from compas_fd.solvers import fd_numpy

SPAN = 30.0  # between the springing lines, m
BAY = 5.0  # width of one vault, m
VAULTS = 8
LOW = 3.4  # rise of the strip at a vault's low edge, m
STEP = 1.0  # how much higher its other edge is: the clerestory at mid-span, m
CROWN = 0.35  # the S bulges by this much in the middle of the vault, m
SPRINGING = 5.0  # height of the springing lines above the floor, m
BRICK = (0.25, 0.12, 0.055)  # hollow ceramic brick: length (across the hall), width (along the span), thickness
JOINT = 0.012
PIER = 0.5  # side of a brick pier, m
MULLION = 0.6  # spacing of the clerestory mullions, m
BEAM = (0.45, 0.6)  # edge beam: width and depth, m


def catenary(rise: float, n: int = 301, iterations: int = 80) -> np.ndarray:
    """The inverted hanging chain across the span with the given rise, as (x, z) points."""
    x = np.linspace(-SPAN / 2, SPAN / 2, n)
    vertices = np.zeros((n, 3))
    vertices[:, 0] = x
    edges = [(i, i + 1) for i in range(n - 1)]
    q = 10.0
    for _ in range(iterations):
        lengths = np.linalg.norm(np.diff(vertices, axis=0), axis=1)
        weight = np.zeros(n)
        weight[:-1] += lengths / 2
        weight[1:] += lengths / 2
        loads = np.zeros((n, 3))
        loads[:, 2] = -weight
        result = fd_numpy(vertices=vertices, fixed=[0, n - 1], edges=edges, forcedensities=[q] * len(edges), loads=loads)
        vertices = np.asarray(result.vertices, dtype=float)
        q *= -vertices[:, 2].min() / rise
    return np.column_stack((vertices[:, 0], -vertices[:, 2]))


def strip_rise(t: np.ndarray) -> np.ndarray:
    """The rise of the strip at t across a vault, from its low edge (0) to its high edge (1).

    An S with level ends, so the shell meets the clerestory frames square, and a crown.
    """
    return LOW + STEP * (t - np.sin(2 * pi * t) / (2 * pi)) + CROWN * np.sin(pi * t)


def vault_start(vault: int) -> float:
    return -VAULTS * BAY / 2 + vault * BAY


class Surface:
    """The vaults as one surface z(x, y), interpolated between form-found strips."""

    def __init__(self, samples: int = 33) -> None:
        # The strips' shapes only depend on their rise, so find them for a range of rises.
        sampled = strip_rise(np.linspace(0.0, 1.0, 201))
        self.rises = np.linspace(sampled.min(), sampled.max(), samples)
        curves = [catenary(rise) for rise in self.rises]
        self.x = curves[0][:, 0]
        # Normalized shapes: height divided by rise, for each rise.
        self.shapes = np.array([curve[:, 1] / rise for curve, rise in zip(curves, self.rises)])

    def z(self, x: np.ndarray, y: np.ndarray, vault: int) -> np.ndarray:
        """Heights on one vault, bilinear in the table of form-found strip shapes."""
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        rise = strip_rise(np.clip((y - vault_start(vault)) / BAY, 0.0, 1.0))
        tr = np.clip((rise - self.rises[0]) / (self.rises[1] - self.rises[0]), 0, len(self.rises) - 1 - 1e-9)
        tx = np.clip((x - self.x[0]) / (self.x[1] - self.x[0]), 0, len(self.x) - 1 - 1e-9)
        ir, ix = tr.astype(int), tx.astype(int)
        wr, wx = tr - ir, tx - ix
        s = self.shapes
        shape = (1 - wr) * ((1 - wx) * s[ir, ix] + wx * s[ir, ix + 1]) + wr * ((1 - wx) * s[ir + 1, ix] + wx * s[ir + 1, ix + 1])
        return SPRINGING + rise * shape

    def frame(self, x: float, y: float, vault: int, h: float = 1e-3) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Point, tangent across the hall, tangent along the span and normal at (x, y) on a vault."""

        def z(a: float, b: float) -> float:
            return float(self.z(np.array([a]), np.array([b]), vault)[0])

        zx = (z(x + h, y) - z(x - h, y)) / (2 * h)
        zy = (z(x, y + h) - z(x, y - h)) / (2 * h)
        z = z(x, y)
        across = np.array([0.0, 1.0, zy])
        along = np.array([1.0, 0.0, zx])
        normal = np.cross(along, across)
        normal /= np.linalg.norm(normal)
        across /= np.linalg.norm(across)
        along -= across * (along @ across)
        along /= np.linalg.norm(along)
        return np.array([x, y, z]), across, along, normal


def arc_positions(values: np.ndarray, heights: np.ndarray, step: float, offset: float) -> np.ndarray:
    """Where to place units every `step` of arc length along a curve given by values and heights."""
    arc = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(values), np.diff(heights)))))
    s = np.arange(offset + step / 2, arc[-1] - step / 2 + 1e-9, step)
    return np.interp(s, arc, values)


def vault_bricks(surface: Surface) -> list[dict]:
    """Rows of flat bricks across each vault, stepping along the span by the arc length of its middle strip."""
    length, width, thickness = BRICK
    xs = np.linspace(-SPAN / 2, SPAN / 2, 2001)
    bricks = []
    for vault in range(VAULTS):
        y0 = vault_start(vault)
        middle = np.full_like(xs, y0 + BAY / 2)
        rows = arc_positions(xs, surface.z(xs, middle, vault) - SPRINGING, width + JOINT, 0.0)
        ys = np.linspace(y0, y0 + BAY, 801)
        for row, x in enumerate(rows):
            offset = 0.5 * (length + JOINT) * (row % 2)
            for y in arc_positions(ys, surface.z(np.full_like(ys, x), ys, vault), length + JOINT, offset):
                point, across, along, normal = surface.frame(float(x), float(y), vault)
                center = point + normal * thickness / 2
                bricks.append({"kind": "vault", "vault": vault, "row": row, "frame": [center.round(5).tolist(), across.round(6).tolist(), along.round(6).tolist()], "size": list(BRICK)})
    return bricks


def clerestories(surface: Surface) -> list[dict]:
    """The glazing in each step between vaults: vertical panes between mullions, following the arch."""
    items = []
    for vault in range(VAULTS - 1):
        y = vault_start(vault + 1)
        xs = np.arange(-SPAN / 2 + MULLION, SPAN / 2, MULLION)
        top = surface.z(xs, np.full_like(xs, y), vault)  # this vault's high edge
        bottom = surface.z(xs, np.full_like(xs, y), vault + 1) + BRICK[2]  # the next vault's low edge, on top of its bricks
        for x, z0, z1 in zip(xs, bottom, top):
            if z1 - z0 < 0.08:
                continue
            items.append({"kind": "mullion", "frame": [[float(x), y, float((z0 + z1) / 2)], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], "size": [0.05, 0.08, float(z1 - z0)]})
        for x0, x1 in zip(xs[:-1], xs[1:]):
            xm = (x0 + x1) / 2
            z0 = float(surface.z(np.array([xm]), np.array([y]), vault + 1)[0]) + BRICK[2]
            z1 = float(surface.z(np.array([xm]), np.array([y]), vault)[0])
            if z1 - z0 < 0.08:
                continue
            items.append({"kind": "glass", "frame": [[float(xm), y, (z0 + z1) / 2], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], "size": [float(x1 - x0 - 0.05), 0.012, z1 - z0]})
    return items


def mortar_bed(surface: Surface, vault: int, nx: int = 241, ny: int = 61) -> dict:
    """The mortar inside one vault's brick layer, as a grid of points; it fills the joints."""
    y0 = vault_start(vault)
    x, y = np.meshgrid(np.linspace(-SPAN / 2, SPAN / 2, nx), np.linspace(y0 + 0.02, y0 + BAY - 0.02, ny), indexing="ij")
    z = surface.z(x, y, vault)
    zx = np.gradient(z, x[:, 0], axis=0)
    zy = np.gradient(z, y[0, :], axis=1)
    normals = np.stack((-zx, -zy, np.ones_like(z)), axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    points = np.stack((x, y, z), axis=-1) + normals * BRICK[2] * 0.5
    return {"kind": "mortar", "grid": points.round(4).tolist()}


def pier_bricks(x: float, y: float, height: float) -> list[dict]:
    """A square brick pier, two bricks a side, with the courses turned by a quarter each time."""
    length, width, thickness = BRICK
    bricks = []
    for course in range(int(height // (thickness + JOINT))):
        z = (course + 0.5) * (thickness + JOINT)
        turned = course % 2 == 1
        for side in (-1, 1):
            if turned:
                center, xaxis, yaxis = [x + side * PIER / 4, y, z], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]
            else:
                center, xaxis, yaxis = [x, y + side * PIER / 4, z], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
            bricks.append({"kind": "pier", "frame": [center, xaxis, yaxis], "size": [PIER - JOINT, PIER / 2 - JOINT, thickness]})
    return bricks


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "hall.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    surface = Surface()
    bricks = vault_bricks(surface)
    half = VAULTS * BAY / 2
    supports = []
    pier_height = SPRINGING - BEAM[1]
    for end in (-1, 1):
        x = end * (SPAN / 2 + BEAM[0] / 2 - 0.05)
        supports.append({"kind": "beam", "frame": [[x, 0.0, SPRINGING - BEAM[1] / 2], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]], "size": [2 * half + PIER, BEAM[0], BEAM[1]]})
        for k in range(VAULTS + 1):
            bricks += pier_bricks(x, -half + k * BAY, pier_height)
    # A tie across the span under every valley, at springing level.
    ties = [{"kind": "tie", "start": [-SPAN / 2, -half + k * BAY, SPRINGING - 0.15], "end": [SPAN / 2, -half + k * BAY, SPRINGING - 0.15], "radius": 0.025} for k in range(VAULTS + 1)]
    mortar = [mortar_bed(surface, vault) for vault in range(VAULTS)]
    glazing = clerestories(surface)
    print(f"strips form found and {len(bricks)} bricks laid in {time.perf_counter() - started:.1f} s", flush=True)

    # One vault's bricks as a compas_assembly Assembly, with their contact interfaces.
    started = time.perf_counter()
    assembly = Assembly()
    for brick in bricks:
        if brick["kind"] == "vault" and brick["vault"] == VAULTS // 2:
            point, xaxis, yaxis = brick["frame"]
            assembly.add_block(Block.from_shape(Box(*brick["size"], frame=Frame(point, xaxis, yaxis))))
    assembly_interfaces_numpy(assembly, nmax=10, tmax=0.02, amin=1e-4)
    contacts = assembly.graph.number_of_edges()
    blocks = assembly.graph.number_of_nodes()
    print(f"one vault: {blocks} blocks, {contacts} contact interfaces, in {time.perf_counter() - started:.1f} s", flush=True)

    low = surface.z(np.array([0.0]), np.array([vault_start(0)]), 0)[0] - SPRINGING
    high = surface.z(np.array([0.0]), np.array([vault_start(1)]), 0)[0] - SPRINGING
    data = {
        "parameters": {"span": SPAN, "bay": BAY, "vaults": VAULTS, "low": LOW, "step": STEP, "crown": CROWN, "springing": SPRINGING, "brick": BRICK, "joint": JOINT},
        "checks": {"low_edge_rise": round(float(low), 4), "high_edge_rise": round(float(high), 4), "clerestory_at_midspan": round(float(high - low), 4), "vault_blocks": blocks, "vault_contacts": contacts},
        "bricks": bricks,
        "supports": supports,
        "ties": ties,
        "mortar": mortar,
        "glazing": glazing,
    }
    out.write_text(json.dumps(data))
    print(json.dumps(data["checks"]), flush=True)


if __name__ == "__main__":
    main()
