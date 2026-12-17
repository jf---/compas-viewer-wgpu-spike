# compas_viewer on wgpu: a spike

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
- Everything renders offscreen. Presenting in a Qt window is not measured.
- One machine, one kind of geometry.

## Run it

    uv venv --python 3.13 && uv pip install compas_viewer==3.0.0 pygfx==0.18.0 psutil matplotlib
    .venv/bin/python bench/run.py       # about 20 minutes, --quick for a short run
    .venv/bin/python bench/report.py

A process that passes 10 GB of memory is stopped.
