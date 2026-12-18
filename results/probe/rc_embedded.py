from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from rendercanvas.qt import QRenderWidget

app = QApplication([])
window = QWidget()
QVBoxLayout(window).addWidget(canvas := QRenderWidget(update_mode="continuous"))
canvas.request_draw(lambda: None)
window.show()
QTimer.singleShot(500, window.close)
app.exec()
print("exiting", flush=True)
