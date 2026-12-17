"""Run one example unchanged on a chosen backend, grab the window, then close it."""
import os, runpy, sys, traceback
backend, path, out = sys.argv[1:4]
sys.argv = [path]
sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
from PySide6.QtCore import QTimer
import compas_viewer, compas_viewer.viewer as vm
init, show = vm.Viewer.__init__, vm.Viewer.show
def patched_init(self, *a, **k):
    if backend != "default":
        k.update(_standalone_viewport=True, _viewport_backend=backend)
    init(self, *a, **k)
def patched_show(self, *a, **k):
    def grab():
        try:
            r = self.renderer
            print("RENDERER", type(r).__name__, "OBJECTS", len(tuple(self.scene.objects)), flush=True)
            r.grabFramebuffer().save(out)
            self.state.set('renderer.view','perspective'); r._set_view('perspective') if hasattr(r,'_set_view') else None
            r.zoom_extents(); r.grabFramebuffer().save(out.replace('.png','.fit.png'))
        except Exception:
            traceback.print_exc()
        finally:
            self.ui.window.widget.close()
    QTimer.singleShot(2500, grab)
    return show(self, *a, **k)
vm.Viewer.__init__, vm.Viewer.show = patched_init, patched_show
errors = []
hook = sys.excepthook
def record(t, e, tb): errors.append(t.__name__); hook(t, e, tb)
sys.excepthook = record
runpy.run_path(path, run_name="__main__")
print("FINISHED", "ERRORS" if errors else "OK", flush=True)
