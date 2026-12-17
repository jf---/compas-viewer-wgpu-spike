# compas_viewer on wgpu: a spike

![A million bricks flying between a vault, a tower, a torus and a sphere](demo/million-bricks.gif)

![A vault, the storm in between, and a close-up of a torus, all made of a million bricks](demo/million-bricks.png)

**A million bricks, each with its own physics, inside compas_viewer.** They assemble into a vault, blow
apart, and settle again as a tower, a torus and a sphere, while you orbit the camera as usual. On an
M1 Max at 2x resolution the full million runs at 65 fps, and 400,000 bricks at about 115 fps on a
120 Hz screen.

The point is not only that it draws fast. A compute shader moves the bricks on the GPU, in the same
buffers that the renderer draws from, so nothing travels back to Python. The macOS version of OpenGL
has no compute shaders. It is one Python file: [demo/million_bricks.py](demo/million_bricks.py).

It runs on the experimental [`wgpu-viewport`](https://github.com/jf---/compas_viewer/tree/wgpu-viewport)
branch of compas_viewer:

    git clone https://github.com/jf---/compas-viewer-wgpu-spike.git && cd compas-viewer-wgpu-spike
    uv venv --python 3.13
    uv pip install "compas_viewer @ git+https://github.com/jf---/compas_viewer.git@wgpu-viewport" "pygfx==0.18.0"
    uv run --no-project python demo/million_bricks.py            # or a smaller number, such as 250000

The bricks are drawn by the demo itself, as one instanced object. They are not a million COMPAS scene
objects, and cannot be selected one by one.

## The benchmark

Measures the released OpenGL renderer of [compas_viewer](https://github.com/compas-dev/compas_viewer) 3.0.0
against two ways of drawing the same scene with [pygfx](https://github.com/pygfx/pygfx) 0.18.
It backs up [compas_viewer#235](https://github.com/compas-dev/compas_viewer/issues/235).

![results](results/results.png)

The chart shows the two real options. The other two cases below are controls that explain the difference.

Numbers: [results/results.md](results/results.md). Raw data: [results/results.json](results/results.json).

## What is compared

| | |
|---|---|
| `gl` | The default `Viewer`, driven through its own `paintGL` and `read_instance_color` |
| `gl-fixed` | The same OpenGL code without the Python loop over every object's settings on every frame |
| `pygfx-naive` | The straightforward port: a pygfx `Mesh` and `Line` for each scene object |
| `pygfx-batched` | The viewer's own batching: merged geometry, matrices and colors in a storage buffer ([bench/batched.py](bench/batched.py)) |

The scene is N boxes of different sizes with faces and edges. It covers the same area for
every N. Each case runs in a fresh process, three times, in interleaved order. Every time
includes the GPU finishing the frame. Before timing, each backend has to return the right
box for nine picks; the score is in the raw data.

## In a live window

The numbers above are rendered offscreen. These are milliseconds between frames in a visible window on
the 120 Hz display, where 8.3 ms is the limit for `wgpu`. Both columns are the opt-in `Viewport` of
compas_viewer, which already avoids the Python loop: the 3.0.0 one on OpenGL, and the experimental
wgpu version ([bench/live_viewport.py](bench/live_viewport.py)).

| Boxes | OpenGL `Viewport` | wgpu `Viewport` |
|---|---:|---:|
| 1,000 opaque | 1.5 | 8.3 |
| 10,000 opaque | 3.5 | 9.3 |
| 1,000 translucent | 52 | 8.4 |
| 10,000 translucent | 502 | 10.2 |

For opaque scenes the OpenGL `Viewport` is faster. A wgpu frame takes 5 to 7 ms, of which about 3 ms is
copying the image back for Qt. Translucent scenes are where wgpu wins, with approximate blending where
different translucent objects overlap.

## Read this before quoting a number

- `gl-fixed` skips the loop entirely. A real fix needs dirty tracking. The opt-in `Viewport`
  in 3.0 already works that way, but it is not what is measured here.
- Antialiasing differs: 4x MSAA in OpenGL, the `ddaa` filter in pygfx, which has no MSAA.
- Translucency differs: both per-object versions sort, `pygfx-batched` uses weighted blending in one
  draw. That is an approximation, and it picks the wrong object in places.
- Moving all objects is one array write in `pygfx-batched` and one call per object in the others.
  OpenGL could upload one array too.
- The pick timings are not like for like, so they are in the tables but not in the chart. The viewer draws an
  ID pass for each pick and widens edges to 8 px so they are easier to hit; pygfx writes IDs during the
  normal frame and does not widen. That is also why the viewer returns a neighboring box for 3 of the 9
  test picks at 10,000 objects. Region snapping with depth is not covered.
- Apart from the live window table, everything renders offscreen.
- One machine, one kind of geometry.

## Run it

    uv venv --python 3.13 && uv pip install compas_viewer==3.0.0 pygfx==0.18.0 psutil matplotlib
    .venv/bin/python bench/run.py       # about 20 minutes, --quick for a short run
    .venv/bin/python bench/report.py

A process that passes 10 GB of memory is stopped.
