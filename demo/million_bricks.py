"""A million bricks with their own physics, inside compas_viewer.

    python demo/million_bricks.py            # needs the wgpu-viewport branch
    python demo/million_bricks.py 250000     # fewer bricks
    python demo/million_bricks.py --record   # write frames for the movie, without a window

A compute shader integrates every brick on the GPU: a spring pulls it to its place on
a COMPAS shape, and turbulence throws it around in between. Nothing is copied back to
Python. Orbit, pan and zoom as usual while it runs.
"""

import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import pygfx as gfx
import wgpu
from pygfx.renderers.wgpu import BaseShader
from pygfx.renderers.wgpu import Binding
from pygfx.renderers.wgpu import register_wgpu_render_function
from pygfx.renderers.wgpu.engine.update import ensure_wgpu_object
from PySide6.QtCore import QTimer

from compas.colors import Color
from compas.geometry import Box
from compas.geometry import Sphere
from compas.geometry import Torus
from compas_viewer import Viewer
from compas_viewer.config import Config

HOLD = 5.0  # seconds per shape


def brick_vault(n: int) -> np.ndarray:
    """A vault on four supports, the shape COMPAS grew up with."""
    side = int(np.ceil(np.sqrt(n / 4)))
    u, v, layer = np.meshgrid(np.linspace(-1, 1, side), np.linspace(-1, 1, side), np.arange(4), indexing="ij")
    z = 5.2 * (1 - 0.5 * (u**2 + v**2)) * (1 - 0.55 * (u * v) ** 2) - 3.2 * (np.abs(u * v) ** 3)
    pinch = 1 - 0.28 * (1 - np.abs(v)) * np.abs(u) ** 2
    pinch_v = 1 - 0.28 * (1 - np.abs(u)) * np.abs(v) ** 2
    return np.stack([7 * u * pinch_v, 7 * v * pinch, z + 0.05 * layer], -1).reshape(-1, 3)[:n]


def on_surface(shape, n: int, rng: np.random.Generator) -> np.ndarray:
    """Spread points over the triangles of a COMPAS shape, by area."""
    vertices, faces = shape.to_polygonal_surface().to_vertices_and_faces() if not hasattr(shape, "to_vertices_and_faces") else shape.to_vertices_and_faces()
    xyz = np.asarray(vertices, float)
    triangles = np.array([(f[0], f[i], f[i + 1]) for f in faces for i in range(1, len(f) - 1)])
    a, b, c = xyz[triangles[:, 0]], xyz[triangles[:, 1]], xyz[triangles[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    pick = np.sort(rng.choice(len(triangles), n, p=area / area.sum()))
    r1, r2 = np.sqrt(rng.random((n, 1))), rng.random((n, 1))
    return (1 - r1) * a[pick] + r1 * (1 - r2) * b[pick] + r1 * r2 * c[pick]


def tower(n: int) -> np.ndarray:
    """A twisting brick tower."""
    t = np.arange(n) / n
    courses = 160
    level = np.floor(t * courses)
    angle = 2 * np.pi * (t * courses % 1)
    radius = (2.6 + 0.9 * np.sin(level / courses * 9)) * (1 + 0.16 * np.cos(5 * angle + level * 0.06))
    return np.stack([radius * np.cos(angle), radius * np.sin(angle), level / courses * 11 - 1], -1)


class Bricks(gfx.WorldObject):
    """Bricks drawn straight from the buffers that the compute shader writes."""


class BrickMaterial(gfx.Material):
    uniform_type = dict(gfx.Material.uniform_type, size="4xf4")


@register_wgpu_render_function(Bricks, BrickMaterial)
class BrickShader(BaseShader):
    type = "render"

    def get_bindings(self, wobject, shared, scene):
        group = {
            0: Binding("u_stdinfo", "buffer/uniform", shared.uniform_buffer),
            1: Binding("u_wobject", "buffer/uniform", wobject.uniform_buffer),
            2: Binding("u_material", "buffer/uniform", wobject.material.uniform_buffer),
            3: Binding("s_position", "buffer/read_only_storage", wobject.geometry.position, wgpu.ShaderStage.VERTEX),
            4: Binding("s_velocity", "buffer/read_only_storage", wobject.geometry.velocity, wgpu.ShaderStage.VERTEX),
        }
        self.define_bindings(0, group)
        return {0: group}

    def get_pipeline_info(self, wobject, shared):
        return {"primitive_topology": wgpu.PrimitiveTopology.triangle_list, "cull_mode": wgpu.CullMode.none}

    def get_render_info(self, wobject, shared):
        return {"indices": (18, wobject.geometry.position.nitems)}

    def get_code(self):
        return """
{$ include 'pygfx.std.wgsl' $}

@vertex
fn vs_main(@builtin(vertex_index) index: u32, @builtin(instance_index) brick: u32) -> Varyings {
    let center = load_s_position(i32(brick)).xyz;
    let speed = load_s_velocity(i32(brick)).xyz;
    // At most three faces of a box are visible, so draw only those.
    let eye = (u_stdinfo.cam_transform_inv * vec4<f32>(0.0, 0.0, 0.0, 1.0)).xyz;
    let axis = index / 6u;
    var corners = array<vec2<f32>, 6>(vec2(-1.0,-1.0), vec2(1.0,-1.0), vec2(1.0,1.0), vec2(-1.0,-1.0), vec2(1.0,1.0), vec2(-1.0,1.0));
    let corner = corners[index % 6u];
    var normal = vec3<f32>(0.0);
    var local = vec3<f32>(0.0);
    normal[axis] = select(-1.0, 1.0, eye[axis] > center[axis]);
    local[axis] = normal[axis];
    local[(axis + 1u) % 3u] = corner.x;
    local[(axis + 2u) % 3u] = corner.y;
    let world = vec4<f32>(center + local * u_material.size.xyz, 1.0);

    let tint = fract(sin(f32(brick) * 12.9898) * 43758.5453);
    let clay = mix(vec3<f32>(0.62, 0.25, 0.15), vec3<f32>(0.90, 0.56, 0.34), tint);
    let hot = vec3<f32>(0.10, 0.55, 1.0);
    let light = 0.35 + 0.65 * max(dot(normal, normalize(vec3<f32>(0.45, 0.3, 0.85))), 0.0);

    var varyings: Varyings;
    varyings.position = vec4<f32>(u_stdinfo.projection_transform * u_stdinfo.cam_transform * world);
    varyings.color = vec4<f32>(mix(clay, hot, clamp(length(speed) * 0.09, 0.0, 0.9)) * light, 1.0);
    return varyings;
}

@fragment
fn fs_main(varyings: Varyings) -> FragmentOutput {
    var out: FragmentOutput;
    out.color = varyings.color;
    return out;
}
"""


PHYSICS = """
struct Step { time: f32, dt: f32, pull: f32, storm: f32, shape: u32, count: u32, pad0: u32, pad1: u32 };
@group(0) @binding(0) var<uniform> step: Step;
@group(0) @binding(1) var<storage, read_write> position: array<vec4<f32>>;
@group(0) @binding(2) var<storage, read_write> velocity: array<vec4<f32>>;
@group(0) @binding(3) var<storage, read> goals: array<vec4<f32>>;

fn swirl(p: vec3<f32>, t: f32) -> vec3<f32> {
    return vec3<f32>(
        sin(p.y * 0.9 + t) + cos(p.z * 1.3 - t * 0.7),
        sin(p.z * 1.1 + t * 0.8) + cos(p.x * 0.8 + t),
        sin(p.x * 1.2 - t * 0.6) + cos(p.y * 1.0 + t * 1.1),
    );
}

@compute @workgroup_size(256)
fn main(@builtin(global_invocation_id) id: vec3<u32>, @builtin(num_workgroups) groups: vec3<u32>) {
    let i = id.x + id.y * groups.x * 256u;
    if (i >= step.count) { return; }
    let p = position[i].xyz;
    var v = velocity[i].xyz;
    let goal = goals[step.shape * step.count + i].xyz;
    // Every brick reacts at its own moment, so shapes peel apart.
    let own = fract(f32(i) * 0.61803398875);
    let pull = step.pull * (0.35 + 1.3 * own);
    v += ((goal - p) * pull + swirl(p, step.time) * step.storm * (0.5 + own)) * step.dt;
    v *= exp(-step.dt * (1.2 + 0.28 * step.pull));
    velocity[i] = vec4<f32>(v, 0.0);
    position[i] = vec4<f32>(p + v * step.dt, 1.0);
}
"""


class Simulation:
    def __init__(self, viewport, shapes: list[np.ndarray]) -> None:
        self.viewport = viewport
        self.count = n = len(shapes[0])
        self.shapes = len(shapes)
        storage = wgpu.BufferUsage.STORAGE

        def rows(points):
            return np.c_[points, np.ones(len(points))].astype(np.float32)

        rng = np.random.default_rng(1)
        cloud = rng.normal(size=(n, 3)) * 5 + [0, 0, 4]
        self.position = gfx.Buffer(rows(cloud), usage=storage)
        self.velocity = gfx.Buffer(np.zeros((n, 4), np.float32), usage=storage)
        self.goals = gfx.Buffer(np.concatenate([rows(s) for s in shapes]), usage=storage)
        material = BrickMaterial()
        side = 0.028 * (1e6 / n) ** (1 / 3)
        material.uniform_buffer.data["size"] = side * 1.5, side * 0.8, side * 0.55, 0
        self.bricks = Bricks(gfx.Geometry(position=self.position, velocity=self.velocity), material)
        viewport._display_root.add(self.bricks)

        self.device = device = gfx.renderers.wgpu.get_shared().device
        self.uniform = device.create_buffer(size=32, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
        self.pipeline = device.create_compute_pipeline(layout="auto", compute={"module": device.create_shader_module(code=PHYSICS), "entry_point": "main"})
        buffers = [self.uniform, *(ensure_wgpu_object(b) for b in (self.position, self.velocity, self.goals))]
        for b in (self.position, self.velocity, self.goals):
            gfx.renderers.wgpu.engine.update.update_resource(b)
        entries = [{"binding": i, "resource": {"buffer": b, "offset": 0, "size": b.size}} for i, b in enumerate(buffers)]
        self.bindings = device.create_bind_group(layout=self.pipeline.get_bind_group_layout(0), entries=entries)
        self.start = self.last = time.perf_counter()
        self.frames: deque[float] = deque(maxlen=120)

    def step(self, now: float | None = None) -> None:
        """Advance to the current time, or to a given time when recording."""
        now = time.perf_counter() if now is None else now
        elapsed, dt = now - self.start, min(now - self.last, 1 / 30)
        self.frames.append(now - self.last)
        self.last = now
        shape, phase = int(elapsed / HOLD) % self.shapes, elapsed % HOLD
        storm = 26.0 * max(0.0, 1 - phase / 1.3)
        pull = 1.5 + 24.0 * min(max((phase - 0.7) / 2.0, 0.0), 1.0)
        values = np.array([elapsed, dt, pull, storm], np.float32).tobytes() + np.array([shape, self.count, 0, 0], np.uint32).tobytes()
        self.device.queue.write_buffer(self.uniform, 0, values)
        encoder = self.device.create_command_encoder()
        compute = encoder.begin_compute_pass()
        compute.set_pipeline(self.pipeline)
        compute.set_bind_group(0, self.bindings)
        groups = -(-self.count // 256)
        compute.dispatch_workgroups(min(groups, 4096), -(-groups // 4096))
        compute.end()
        self.device.queue.submit([encoder.finish()])


def record(simulation: Simulation, viewport, fps: int = 25, physics: int = 4) -> None:
    """Play one round of shapes at real speed, and save a picture for every movie frame."""
    folder = Path("/tmp/bricks-movie")
    folder.mkdir(exist_ok=True)
    viewport.resize(1000, 620)
    viewport.camera.distance = 21
    simulation.start = simulation.last = 0.0
    seconds = HOLD * (simulation.shapes + 1)
    for frame in range(int(seconds * fps)):
        for part in range(physics):
            simulation.step((frame + (part + 1) / physics) / fps)
        viewport.camera.rotation.set(np.radians(68), 0, 0.6 + 2 * np.pi * frame / fps / (HOLD * simulation.shapes), False)
        if frame >= HOLD * fps:  # the first round starts from a cloud, so the loop begins after it
            viewport.grabFramebuffer().save(str(folder / f"{frame - int(HOLD * fps):04d}.jpg"), quality=92)


def main() -> None:
    n = next((int(a) for a in sys.argv[1:] if a.isdigit()), 1_000_000)
    config = Config()
    config.renderer.view = "perspective"
    config.renderer.show_grid = True
    config.renderer.backgroundcolor = Color.from_hex("#0d1117")
    config.renderer.gridcolor = Color.from_hex("#2a3140")
    viewer = Viewer(config, _standalone_viewport=True, _viewport_backend="wgpu")
    viewport = viewer.renderer
    rng = np.random.default_rng(0)
    torus = Torus(radius_axis=5.0, radius_pipe=1.7)
    sphere = Sphere(4.2)
    shapes = [brick_vault(n), tower(n), on_surface(torus, n, rng) + [0, 0, 3.5], on_surface(sphere, n, rng) + [0, 0, 4.2]]
    simulation = Simulation(viewport, shapes)
    window = viewer.ui.window.widget
    viewport.camera.target.set(0, 0, 3, False)
    viewport.camera.distance = 24
    viewport.camera.rotation.set(np.radians(68), 0, 0.6, False)

    if "--record" in sys.argv:
        record(simulation, viewport)
        return

    log = []

    def tick() -> None:
        simulation.step()
        viewport.camera.rotation.set(viewport.camera.rotation.x, 0, viewport.camera.rotation.z + 0.0016, False)
        QTimer.singleShot(0, viewport.update)

    def title() -> None:
        if len(simulation.frames) > 10:
            ms = 1000 * float(np.median(simulation.frames))
            log.append(ms)
            window.setWindowTitle(f"{n:,} bricks   {1000 / ms:.0f} fps   {ms:.1f} ms   compas_viewer + pygfx")

    viewport.frameSwapped.connect(tick)
    timer = QTimer()
    timer.timeout.connect(title)
    timer.start(500)
    QTimer.singleShot(0, viewport.update)
    if "--check" in sys.argv:  # save pictures of every shape, report the frame rate and stop
        for k in range(4):
            QTimer.singleShot(int(1000 * (HOLD * (k + 1) - 0.4)), lambda k=k: viewport.grabFramebuffer().save(f"/tmp/bricks-{k}.png"))
        QTimer.singleShot(int(1000 * (HOLD + 0.9)), lambda: viewport.grabFramebuffer().save("/tmp/bricks-storm.png"))
        QTimer.singleShot(int(4000 * HOLD), window.close)
    viewer.show()
    print(f"{n} bricks, median frame {np.median(log[2:]):.2f} ms, slowest half second {max(log[2:]):.2f} ms", flush=True)


if __name__ == "__main__":
    main()
