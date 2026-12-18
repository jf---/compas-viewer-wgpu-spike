A `QRenderWidget` that is not explicitly closed makes Python crash or hang on exit. With Python 3.13 the process segfaults; with Python 3.15 it never exits.

### Reproduce

```python
from PySide6.QtWidgets import QApplication
from rendercanvas.qt import QRenderWidget

app = QApplication([])
canvas = QRenderWidget()
print("exiting")
```

`QT_QPA_PLATFORM=offscreen python repro.py`

| Platform | Python | Result |
|---|---|---|
| Linux x86_64 (Ubuntu 24.04) | 3.13.18 | segfault, every run |
| macOS 15.3 arm64 | 3.15.0 | prints `exiting`, then hangs forever |

rendercanvas 3.1.2, PySide6 6.12.0, wgpu 0.33.0. Showing the widget and leaving through `app.exec()` makes no difference.

The more common case is an application that embeds the widget in a window. When the user closes the window, Qt does not send `closeEvent` to child widgets, so `QRenderWidget.closeEvent` never runs and the canvas is never closed:

```python
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from rendercanvas.qt import QRenderWidget

app = QApplication([])
window = QWidget()
QVBoxLayout(window).addWidget(canvas := QRenderWidget(update_mode="continuous"))
canvas.request_draw(lambda: None)
window.show()
QTimer.singleShot(500, window.close)
app.exec()  # segfaults (3.13) or hangs (3.15) after this returns
```

### Where it goes wrong

Qt destroys a queued meta-call event from the C exit handlers, after the interpreter has finalized. The event holds a Python object, and releasing it calls `PyGILState_Ensure`:

Linux, Python 3.13:
```
#0  new_threadstate ()
#1  PyGILState_Ensure.cold ()
#2  ?? () from PySide6/QtCore.abi3.so
#4  QQueuedMetaCallEvent::~QQueuedMetaCallEvent() () from libQt6Core.so.6
...
#12 __run_exit_handlers
#13 exit
```

macOS, Python 3.15 (`sample` of the hung process):
```
exit
  QQueuedMetaCallEvent::~QQueuedMetaCallEvent()
    PyGILState_Ensure
      PyThread_hang_thread
```

The hang is the same fault: since Python 3.14, a thread that asks for the GIL after finalization is parked instead of crashing.

It does not seem to be PySide6 alone. In the same environment, a queued `Signal(object)` left pending at exit, or a pending `QTimer.singleShot`, exits cleanly. Turning off `QtLoop._use_call_later_via_thread` does not help, and neither does `QCoreApplication.removePostedEvents(None)` in an `atexit` hook.

### Workaround and a possible fix

Calling `canvas.close()` before the interpreter exits avoids it in both examples. So rendercanvas could do that itself. Closing every canvas from `QApplication.aboutToQuit` and from an `atexit` hook fixes both examples above:

```python
def close_all():
    for canvas in loop.get_canvases():
        canvas.close()

atexit.register(close_all)
app.aboutToQuit.connect(close_all)
```

I ran into this while giving compas_viewer a pygfx viewport, which now closes its canvas when the viewport is released.
