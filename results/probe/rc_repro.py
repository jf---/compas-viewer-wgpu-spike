"""Same, without request_draw."""
from PySide6.QtWidgets import QApplication
from rendercanvas.qt import QRenderWidget
app = QApplication([])
canvas = QRenderWidget()
print("exiting", flush=True)
