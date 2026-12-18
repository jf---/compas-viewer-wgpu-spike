"""Split the cost of one frame on its way from pygfx to a Qt window. Opens no window."""

import time

import numpy as np
import pygfx as gfx
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage
from PySide6.QtGui import QPainter

W, H = 2560, 1600


def timed(name, action, count=60):
    for _ in range(5):
        action()
    times = []
    for _ in range(count):
        start = time.perf_counter()
        action()
        times.append(time.perf_counter() - start)
    print(f"{name:52s} {1000 * np.median(times):6.2f} ms", flush=True)


F = QImage.Format
pixels = np.full((H, W, 4), 255, np.uint8)
for name in ("Format_ARGB32_Premultiplied", "Format_RGB32"):
    target = QImage(W, H, getattr(F, name))
    for source in ("Format_RGBA8888", "Format_RGBX8888", "Format_RGBA8888_Premultiplied", "Format_ARGB32_Premultiplied", "Format_RGB32"):
        image = QImage(pixels, W, H, 4 * W, getattr(F, source))
        for mode in (QPainter.CompositionMode.CompositionMode_SourceOver, QPainter.CompositionMode.CompositionMode_Source):

            def paint():
                painter = QPainter(target)
                painter.setCompositionMode(mode)
                painter.drawImage(QRect(0, 0, W, H), image, QRect(0, 0, W, H))
                painter.end()

            timed(f"{source[7:]} on {name[7:]}, {mode.name[16:]}", paint)

texture = gfx.Texture(dim=2, size=(W, H, 1), format="bgra8unorm")
renderer = gfx.WgpuRenderer(texture, pixel_scale=1, enable_events=False)
scene = gfx.Scene()
scene.add(gfx.Background.from_color("#fff"))
camera = gfx.NDCCamera()
queue = renderer.device.queue


def render():
    renderer.render(scene, camera)
    queue.on_submitted_work_done_sync()


timed("render an empty scene, ddaa", render)
import wgpu

buffer = renderer.device.create_buffer(size=4 * W * H, usage=wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.MAP_READ)
gpu_texture = renderer.device.create_texture(size=(W, H, 1), format="bgra8unorm", usage=wgpu.TextureUsage.COPY_SRC | wgpu.TextureUsage.RENDER_ATTACHMENT)


def download():
    encoder = renderer.device.create_command_encoder()
    encoder.copy_texture_to_buffer({"texture": gpu_texture}, {"buffer": buffer, "bytes_per_row": 4 * W, "rows_per_image": H}, (W, H, 1))
    queue.submit([encoder.finish()])
    buffer.map_sync("READ")
    np.frombuffer(buffer.read_mapped(copy=False), np.uint8)[:].copy()
    buffer.unmap()


timed("download to the CPU, one copy", download)
