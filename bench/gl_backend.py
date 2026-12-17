"""The released compas_viewer, driven through its own renderer.

`fix_settings=True` is the control experiment. The viewer compares the settings of
every object in Python on every frame (`BufferManager.update_settings`). The control
skips that while nothing changed, and leaves the OpenGL code untouched.
"""

import numpy as np
import scene as sc
from OpenGL import GL
from PySide6.QtCore import Qt

from compas.colors import Color
from compas.geometry import Transformation
from compas_viewer import Viewer
from compas_viewer.config import Config


class GLBackend:
    def __init__(self, data: sc.SceneData, fix_settings: bool = False) -> None:
        config = Config()
        config.renderer.show_grid = False
        config.renderer.rendermode = "lighted"
        for part in ("menubar", "toolbar", "statusbar", "sidebar", "sidedock"):
            getattr(config.ui, part).show = False
        config.camera.fov, config.camera.near, config.camera.far = sc.FOV, sc.NEAR, sc.FAR
        self.viewer = Viewer(config)
        self.objects = []
        for box, matrix, color in zip(data.boxes, data.matrices, data.colors):
            obj = self.viewer.scene.add(
                box, show_points=False, show_lines=True, show_faces=True, opacity=float(color[3]), facecolor=Color(*map(float, color[:3])), linecolor=Color.black()
            )
            obj.transformation = Transformation.from_matrix(matrix.tolist())
            self.objects.append(obj)

        self.renderer = self.viewer.renderer
        window = self.viewer.ui.window.widget
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.renderer.setFixedSize(*sc.LOGICAL_SIZE)
        self.viewer.running = True
        window.show()
        self.viewer.app.processEvents()
        self.renderer._idle_timer.stop()
        self.renderer.camera.target.set(0, 0, 0, False)
        self.renderer.camera.distance = sc.DISTANCE
        self.renderer.makeCurrent()
        self.renderer.paintGL()
        self.finish()

        if fix_settings:
            self.renderer.buffer_manager.update_settings = lambda: None

        ratio = self.renderer.devicePixelRatio()
        self.info = {
            "gpu": GL.glGetString(GL.GL_RENDERER).decode(),
            "api": GL.glGetString(GL.GL_VERSION).decode(),
            "pixel_ratio": ratio,
            "framebuffer": [int(s * ratio) for s in sc.LOGICAL_SIZE],
            "antialiasing": f"MSAA {GL.glGetIntegerv(GL.GL_SAMPLES)}x",
        }

    def draw(self, angle: float) -> None:
        self.renderer.camera.rotation.set(sc.PITCH, 0, angle, False)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.renderer.defaultFramebufferObject())
        self.renderer.paintGL()

    def finish(self) -> None:
        GL.glFinish()

    def move(self, indices: np.ndarray, matrices: np.ndarray) -> None:
        for index, matrix in zip(indices, matrices):
            obj = self.objects[index]
            obj.transformation = Transformation.from_matrix(matrix.tolist())
            self.renderer.buffer_manager.update_object_transform(obj)

    def pick(self, x: float, y: float) -> int | None:
        pixel = self.renderer.read_instance_color((int(x), int(y), int(x), int(y)))[-2]
        obj = self.viewer.scene.instance_colors.get(tuple(int(v) for v in pixel))
        return self.objects.index(obj) if obj is not None else None

    def image(self) -> np.ndarray:
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.renderer.defaultFramebufferObject())
        qimage = self.renderer.grabFramebuffer().convertToFormat(self._rgb())
        data = np.frombuffer(qimage.constBits(), np.uint8).reshape(qimage.height(), qimage.bytesPerLine())
        image = data[:, : qimage.width() * 3].reshape(qimage.height(), qimage.width(), 3).copy()
        self.renderer.makeCurrent()
        return image

    @staticmethod
    def _rgb():
        from PySide6.QtGui import QImage

        return QImage.Format.Format_RGB888
