"""pygfx, two ways: one world object per scene object, or compas_viewer's batching."""

from math import atan
from math import cos
from math import degrees
from math import radians
from math import sin
from math import tan

import batched
import numpy as np
import pygfx as gfx
import scene as sc


class _PygfxBackend:
    def __init__(self, data: sc.SceneData, pixel_ratio: float) -> None:
        size = tuple(int(s * pixel_ratio) for s in sc.LOGICAL_SIZE)
        self.ratio = pixel_ratio
        self.target = gfx.Texture(dim=2, size=(*size, 1), format="rgba8unorm")
        # Same number of rendered pixels as OpenGL. MSAA does not exist in pygfx,
        # so its post-processing filter stands in for the viewer's 4x MSAA.
        self.gfx = gfx.renderers.WgpuRenderer(self.target, pixel_scale=1, ppaa="ddaa")
        # pygfx applies the angle to the mean of width and height, compas_viewer to the height.
        aspect = sc.LOGICAL_SIZE[0] / sc.LOGICAL_SIZE[1]
        fov = degrees(2 * atan(tan(radians(sc.FOV) / 2) * (1 + aspect) / 2))
        self.camera = gfx.PerspectiveCamera(fov, aspect, depth_range=(sc.NEAR, sc.FAR))
        self.camera.world.reference_up = (0, 0, 1)
        self.root = gfx.Scene()
        self.root.add(gfx.Background.from_color("#fff"))
        self.build(data)
        self.draw(0.0)
        self.finish()
        info = self.gfx.device.adapter.info
        self.info = {
            "gpu": info["device"],
            "api": info["backend_type"],
            "pixel_ratio": pixel_ratio,
            "framebuffer": list(size),
            "antialiasing": "ddaa",
        }

    def build(self, data: sc.SceneData) -> None:
        raise NotImplementedError

    def draw(self, angle: float) -> None:
        horizontal = sc.DISTANCE * sin(sc.PITCH)
        self.camera.local.position = (horizontal * sin(angle), -horizontal * cos(angle), sc.DISTANCE * cos(sc.PITCH))
        self.camera.look_at((0, 0, 0))
        self.gfx.render(self.root, self.camera)

    def finish(self) -> None:
        self.gfx.device.queue.on_submitted_work_done_sync()

    def _pick_info(self, x: float, y: float) -> dict:
        width, height = self.gfx.logical_size
        return self.gfx.get_pick_info((x / sc.LOGICAL_SIZE[0] * width, y / sc.LOGICAL_SIZE[1] * height))

    def image(self) -> np.ndarray:
        return self.gfx.snapshot()[..., :3]


class NaiveBackend(_PygfxBackend):
    """The straightforward port: a mesh and a line object for each scene object."""

    def build(self, data: sc.SceneData) -> None:
        self.groups = []
        self.index = {}
        self.camera.add(gfx.PointLight("#fff", 3, decay=0))
        self.root.add(self.camera)
        edge_material = gfx.LineSegmentMaterial(color="#000", thickness=1, pick_write=True)
        for i, (box, matrix, color) in enumerate(zip(data.boxes, data.matrices, data.colors)):
            vertices, triangles, edges = sc.box_arrays(box)
            # Translucent faces are sorted and blended without writing depth, as in compas_viewer.
            blending = {} if color[3] == 1 else {"alpha_mode": "blend", "depth_write": False}
            material = gfx.MeshPhongMaterial(color=color[:3].tolist(), flat_shading=True, side="front", opacity=float(color[3]), pick_write=True, **blending)
            mesh = gfx.Mesh(gfx.Geometry(positions=vertices, indices=triangles), material)
            mesh.add(gfx.Line(gfx.Geometry(positions=vertices[edges].reshape(-1, 3)), edge_material))
            mesh.local.matrix = matrix
            self.root.add(mesh)
            self.groups.append(mesh)
            self.index[mesh] = self.index[mesh.children[0]] = i

    def move(self, indices: np.ndarray, matrices: np.ndarray) -> None:
        for index, matrix in zip(indices, matrices):
            self.groups[index].local.matrix = matrix

    def pick(self, x: float, y: float) -> int | None:
        return self.index.get(self._pick_info(x, y)["world_object"])


class BatchedBackend(_PygfxBackend):
    """One merged object with the per-object matrices in a storage buffer."""

    def build(self, data: sc.SceneData) -> None:
        arrays = [sc.box_arrays(box) for box in data.boxes]
        counts = np.array([len(v) for v, _, _ in arrays])
        starts = np.concatenate([[0], np.cumsum(counts)[:-1]]).astype(np.uint32)
        objects = np.zeros(len(arrays), batched.OBJECT_DTYPE)
        objects["matrix"] = data.matrices.transpose(0, 2, 1)
        objects["color"] = data.colors
        self.objects = gfx.Buffer(objects, nitems=len(objects), force_contiguous=True)
        shared = {
            "positions": gfx.Buffer(np.concatenate([v for v, _, _ in arrays])),
            "object_ids": gfx.Buffer(np.repeat(np.arange(len(arrays), dtype=np.uint32), counts)),
            "objects": self.objects,
        }
        triangles = np.concatenate([t + s for (_, t, _), s in zip(arrays, starts)]).astype(np.uint32)
        edges = np.concatenate([e + s for (_, _, e), s in zip(arrays, starts)]).astype(np.uint32)
        # Order-independent, so translucent objects still take a single draw.
        mode = "solid" if data.colors[:, 3].min() == 1 else "weighted_blend"
        faces = batched.BatchFaceMaterial(alpha_mode=mode, pick_write=True)
        lines = batched.BatchEdgeMaterial(thickness=1, pick_write=True)
        self.root.add(batched.Batch(gfx.Geometry(indices=triangles, **shared), faces))
        self.root.add(batched.Batch(gfx.Geometry(indices=edges, **shared), lines))

    def move(self, indices: np.ndarray, matrices: np.ndarray) -> None:
        self.objects.data["matrix"][indices] = matrices.transpose(0, 2, 1)
        self.objects.update_range(int(indices[0]), int(indices[-1] - indices[0] + 1))

    def pick(self, x: float, y: float) -> int | None:
        return self._pick_info(x, y).get("object_index")
