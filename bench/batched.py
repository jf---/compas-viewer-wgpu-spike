"""compas_viewer's batching, expressed as a pygfx world object.

All geometry is merged. Every vertex carries an object index, which looks up that
object's matrix and color in one storage buffer. N objects take one draw for the
faces and one for the edges. Edges are expanded to quads in the vertex shader, since
WebGPU has no geometry shaders.
"""

import numpy as np
import pygfx as gfx
import wgpu
from pygfx.renderers.wgpu import BaseShader
from pygfx.renderers.wgpu import Binding
from pygfx.renderers.wgpu import register_wgpu_render_function

OBJECT_DTYPE = np.dtype([("matrix", np.float32, (4, 4)), ("color", np.float32, (4,))])


class Batch(gfx.WorldObject):
    """Merged primitives: triangles (m, 3) or segments (m, 2) into shared positions."""

    def _wgpu_get_pick_info(self, pick_value: int) -> dict:
        return {"object_index": (pick_value >> 20) & (2**26 - 1)}


class BatchFaceMaterial(gfx.Material):
    pass


class BatchEdgeMaterial(gfx.Material):
    uniform_type = dict(gfx.Material.uniform_type, thickness="f4")

    def __init__(self, *, thickness: float = 1.0, **kwargs) -> None:
        super().__init__(**kwargs)
        self.uniform_buffer.data["thickness"] = thickness


class _BatchShader(BaseShader):
    type = "render"
    vertices_per_primitive = 3
    cull = wgpu.CullMode.back

    def get_bindings(self, wobject, shared, scene):
        geometry = wobject.geometry
        storage = "buffer/read_only_storage"
        bindings = {
            0: Binding("u_stdinfo", "buffer/uniform", shared.uniform_buffer),
            1: Binding("u_wobject", "buffer/uniform", wobject.uniform_buffer),
            2: Binding("u_material", "buffer/uniform", wobject.material.uniform_buffer),
            3: Binding("s_positions", storage, geometry.positions, "VERTEX"),
            4: Binding("s_indices", storage, geometry.indices, "VERTEX"),
            5: Binding("s_object_ids", storage, geometry.object_ids, "VERTEX"),
        }
        self.define_bindings(0, bindings)
        return {0: bindings, 1: {0: Binding("s_objects", storage, geometry.objects, "VERTEX")}}

    def get_pipeline_info(self, wobject, shared):
        return {"primitive_topology": wgpu.PrimitiveTopology.triangle_list, "cull_mode": self.cull}

    def get_render_info(self, wobject, shared):
        return {"indices": (wobject.geometry.indices.nitems * self.vertices_per_primitive, 1)}


COMMON = """
{$ include 'pygfx.std.wgsl' $}

struct ObjectInfo { transform: mat4x4<f32>, color: vec4<f32> };
@group(1) @binding(0) var<storage, read> s_objects: array<ObjectInfo>;

fn to_view(vertex: i32, object: u32) -> vec4<f32> {
    let model_pos = vec4<f32>(load_s_positions(vertex), 1.0);
    return u_stdinfo.cam_transform * u_wobject.world_transform * s_objects[object].transform * model_pos;
}
"""

PICK = """
    $$ if write_pick
    out.pick = pick_pack(u_wobject.global_id, 20) + pick_pack(varyings.object_index, 26);
    $$ endif
"""


@register_wgpu_render_function(Batch, BatchFaceMaterial)
class BatchFaceShader(_BatchShader):
    def get_code(self):
        return (
            COMMON
            + """
@vertex
fn vs_main(@builtin(vertex_index) index: u32) -> Varyings {
    let vertex = i32(load_s_indices(i32(index / 3u))[index % 3u]);
    let object = u32(load_s_object_ids(vertex));
    let view_pos = to_view(vertex, object);
    var varyings: Varyings;
    varyings.position = vec4<f32>(u_stdinfo.projection_transform * view_pos);
    varyings.view_pos = vec3<f32>(view_pos.xyz);
    varyings.color = vec4<f32>(s_objects[object].color);
    varyings.object_index = u32(object);
    return varyings;
}

@fragment
fn fs_main(varyings: Varyings) -> FragmentOutput {
    // The same headlight with flat normals as compas_viewer's model.frag.
    let normal = normalize(cross(dpdx(varyings.view_pos), dpdy(varyings.view_pos)));
    let light = abs(dot(normal, normalize(-varyings.view_pos)));
    var out: FragmentOutput;
    out.color = vec4<f32>(srgb2physical(varyings.color.rgb * light), varyings.color.a * u_material.opacity);
"""
            + PICK
            + """
    return out;
}
"""
        )


@register_wgpu_render_function(Batch, BatchEdgeMaterial)
class BatchEdgeShader(_BatchShader):
    vertices_per_primitive = 6
    cull = wgpu.CullMode.none

    def get_code(self):
        return (
            COMMON
            + """
@vertex
fn vs_main(@builtin(vertex_index) index: u32) -> Varyings {
    let segment = load_s_indices(i32(index / 6u));
    let object = u32(load_s_object_ids(i32(segment.x)));
    var ends = array<vec4<f32>, 2>(
        u_stdinfo.projection_transform * to_view(i32(segment.x), object),
        u_stdinfo.projection_transform * to_view(i32(segment.y), object),
    );
    // (end, side) for the two triangles of the quad
    var corners = array<vec2<f32>, 6>(
        vec2(0.0, -1.0), vec2(1.0, -1.0), vec2(1.0, 1.0), vec2(0.0, -1.0), vec2(1.0, 1.0), vec2(0.0, 1.0),
    );
    let corner = corners[index % 6u];
    let half_size = u_stdinfo.logical_size / 2.0;
    let delta = (ends[1].xy / ends[1].w - ends[0].xy / ends[0].w) * half_size;
    let along = delta / max(length(delta), 1e-6);
    var pos = ends[i32(corner.x)];
    let offset = vec2<f32>(-along.y, along.x) * corner.y * u_material.thickness / 2.0 / half_size;
    pos = vec4<f32>(pos.xy + offset * pos.w, pos.z - 1e-5 * pos.w, pos.w);
    var varyings: Varyings;
    varyings.position = vec4<f32>(pos);
    varyings.object_index = u32(object);
    return varyings;
}

@fragment
fn fs_main(varyings: Varyings) -> FragmentOutput {
    var out: FragmentOutput;
    out.color = vec4<f32>(0.0, 0.0, 0.0, u_material.opacity);
"""
            + PICK
            + """
    return out;
}
"""
        )
