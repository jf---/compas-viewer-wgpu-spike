@tomvanmele @petrasvestartas an update, and a correction of where the time actually went.

![A brick hall after Eladio Dieste: Gaussian vaults with clerestories, 38,204 bricks](https://raw.githubusercontent.com/jf---/compas-viewer-wgpu-spike/main/results/dieste/hero.small.png)

![Inside the hall, light through the clerestories](https://raw.githubusercontent.com/jf---/compas-viewer-wgpu-spike/main/results/dieste/inside.small.png)

A hall after Eladio Dieste: nine Gaussian vaults with their clerestory steps, 38,204 bricks. Every strip is a catenary from compas_fd's force density, laid in brick and checked for contacts with compas_assembly (which needed [a small fix](https://github.com/BlockResearchGroup/compas_assembly/pull/15) first). Shown in the wgpu viewport, in the new realistic mode, in 41 ms a frame on an M1 Max.

**The first attempt took 410 seconds to put those bricks in the scene.** Not the GPU, not Python: two quadratic loops in COMPAS itself.

- `Scene` checked whether an item was still referenced by scanning every object, once per object added.
- `TreeNode.add` checked for an existing child with `node in self._children`, a list scan, once per object added.

Both are fixed in [compas#1574](https://github.com/compas-dev/compas/pull/1574). Adding 40,000 objects went from 343.7 s to about 1 s. Nothing was rewritten in another language; two lookups became O(1).

The per-object model still costs about 0.2 ms an object in compas_viewer (drawing conversion, and buffers grown with `np.append`, which is quadratic again). That is fine for thousands of objects and wrong for a million. So the branch now has a batched path:

```python
from compas_viewer.scene import Instances

bricks = Instances(Box(0.25, 0.12, 0.055), transformations, colors=colors)  # (N, 4, 4), (N, 3)
viewer.scene.add(bricks)

bricks.visible[order[:built]] = 1     # the arrays are what the GPU draws from, no copy
bricks.update(order[:built])          # only those rows are uploaded

obj, index = viewer._scene_display.pick_instance(x, y)
```

One scene object, one draw call, picking that returns the brick. On the M1 Max, offscreen, at full resolution including the read-back:

| bricks | build | `scene.add` | frame | peak memory |
|---:|---:|---:|---:|---:|
| 1,000,000 | 0.06 s | 1 ms | 11 ms | 0.54 GB |
| 4,000,000 | 0.2 s | 1 ms | 60 ms | 1.4 GB |

All the looks (shaded, lighted, pygfx, realistic) and ghosting work on instances, with shadows and translucent glass. This is the hall again, built with them: one `Instances` for the vault bricks, one for the piers, one for the glazing, and each frame switches on the next rows ([movie](https://github.com/jf---/compas-viewer-wgpu-spike/blob/main/results/dieste/dieste-build.mp4), [script](https://github.com/jf---/compas-viewer-wgpu-spike/blob/main/bench/dieste_build.py)):

![The Dieste hall going up: piers, beams and ties, each vault from both springings to its crown, then the clerestory glazing](https://raw.githubusercontent.com/jf---/compas-viewer-wgpu-spike/main/results/dieste/dieste-build.gif)

On Rust: the 410 seconds were two list scans. A compiled language would have made them faster by a constant and kept them quadratic. With the algorithms right, Python hands numpy arrays to the GPU and stays out of the way.

Next I'll build a Dieste-like landscape vault of a million bricks from the same strips, so the instancing has a structure worth looking at.

[Branch](https://github.com/compas-dev/compas_viewer/compare/main...jf---:compas_viewer:wgpu-viewport) · [benchmark scripts](https://github.com/jf---/compas-viewer-wgpu-spike/tree/main/bench)
