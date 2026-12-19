"""Build & export CS2 Phase 2 Step 2.2 Realistic Buildings (Main + LOD1 + LOD2 + settings.json)
faithful to real photographs of:
  1. Longyang Road Maglev Station (2.3:1 flattened elliptical shell, 45-deg slanted visor,
     open white steel lattice hood, horizontal flank louvers, recessed concourse podium,
     ZERO hardcoded text -> ready for optional Write Everywhere station names)
  2. Shanghai Maglev Maintenance Base / Depot (stepped central high-bay + flanking 2-story
     workshop wings, royal-blue ribbed roof, muted teal parapet trim, recessed dark blue-teal
     ribbon windows, CRRC fine vertical ribbing, true 3D extruded & beveled SMT Logo + bold
     forward-italic SMT letters)

Also builds blend/SMT_Station_Preview.blend and blend/SMT_Depot_Preview.blend.
"""

from __future__ import annotations

import json
import math
import os
import sys
from typing import Dict, List, Sequence, Tuple

import bmesh
import bpy
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_building_specs as bspecs
import smt_track_specs as tspecs
from build_smt_meshes import (
    clear_scene,
    create_clean_export_material,
    create_cs2_preview_material,
    export_single_fbx,
)
from build_smt_track_meshes import build_guideway_object, create_track_preview_material
from smt_specs import PROJECT_ROOT, UVRect

TRAIN_EXPORT_ROOT = os.path.join(PROJECT_ROOT, "import_ready")


# ==============================================================================
# Shared BMesh Architectural Helpers
# ==============================================================================
def _finalize_bm(
    bm: bmesh.types.BMesh,
    name: str,
    mat: bpy.types.Material,
    sharp_deg: float = 35.0,
) -> bpy.types.Object:
    # Purge any micro-degenerate faces and orphan vertices before creating mesh
    bad_faces = [f for f in bm.faces if f.calc_area() <= 1e-7]
    if bad_faces:
        bmesh.ops.delete(bm, geom=bad_faces, context="FACES")
    orphan_verts = [v for v in bm.verts if not v.link_faces]
    if orphan_verts:
        bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")

    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    cos_thresh = math.cos(math.radians(sharp_deg))
    bm_s = bmesh.new()
    bm_s.from_mesh(mesh)
    bm_s.edges.ensure_lookup_table()
    for e in bm_s.edges:
        if len(e.link_faces) == 2:
            dot = e.link_faces[0].normal.dot(e.link_faces[1].normal)
            e.smooth = dot >= cos_thresh
        else:
            e.smooth = False
    bm_s.to_mesh(mesh)
    bm_s.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return obj


def _assign_quad_uv(
    face: bmesh.types.BMFace,
    uv_layer,
    rect: UVRect,
    u_scale: float = 1.0,
    v_scale: float = 1.0,
) -> None:
    n = len(face.loops)
    if n == 4:
        raw = [(0.0, 0.0), (u_scale, 0.0), (u_scale, v_scale), (0.0, v_scale)]
    else:
        raw = [(0.5 + 0.45 * math.cos(2 * math.pi * i / n), 0.5 + 0.45 * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for loop, (ru, rv) in zip(face.loops, raw):
        mu, mv = rect.map_uv(min(1.0, max(0.0, ru)), min(1.0, max(0.0, rv)))
        loop[uv_layer].uv = (min(0.999, max(0.001, mu)), min(0.999, max(0.001, mv)))


def add_cs2_box(
    bm: bmesh.types.BMesh,
    uv_layer,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    rect_side: UVRect,
    rect_top: UVRect | None = None,
    rect_front: UVRect | None = None,
    skip_bottom: bool = False,
    skip_faces: set[str] | None = None,
    tile_x: float = 1.0,
    tile_y: float = 1.0,
) -> None:
    """Create an outward-normal axis-aligned box in CS2 coords, culling any hidden `skip_faces`."""
    skip = set(skip_faces) if skip_faces else set()
    if skip_bottom:
        skip.add("bottom")

    p0 = bspecs.cs2_to_blender(x0, y0, z0)
    p1 = bspecs.cs2_to_blender(x1, y1, z1)
    bx0, bx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
    by0, by1 = min(p0[1], p1[1]), max(p0[1], p1[1])
    bz0, bz1 = min(p0[2], p1[2]), max(p0[2], p1[2])

    v000 = bm.verts.new((bx0, by0, bz0))
    v100 = bm.verts.new((bx1, by0, bz0))
    v110 = bm.verts.new((bx1, by1, bz0))
    v010 = bm.verts.new((bx0, by1, bz0))
    v001 = bm.verts.new((bx0, by0, bz1))
    v101 = bm.verts.new((bx1, by0, bz1))
    v111 = bm.verts.new((bx1, by1, bz1))
    v011 = bm.verts.new((bx0, by1, bz1))

    r_top = rect_top or rect_side
    r_front = rect_front or rect_side
    tx, ty = min(1.0, tile_x), min(1.0, tile_y)

    if "bottom" not in skip:
        f = bm.faces.new((v000, v010, v110, v100))
        _assign_quad_uv(f, uv_layer, rect_side, tx, ty)
    if "top" not in skip:
        f = bm.faces.new((v001, v101, v111, v011))
        _assign_quad_uv(f, uv_layer, r_top, tx, ty)
    if "px" not in skip:  # bx0 = -x1 -> +X_cs2
        f = bm.faces.new((v000, v001, v011, v010))
        _assign_quad_uv(f, uv_layer, rect_side, tx, ty)
    if "nx" not in skip:  # bx1 = -x0 -> -X_cs2
        f = bm.faces.new((v100, v110, v111, v101))
        _assign_quad_uv(f, uv_layer, rect_side, tx, ty)
    if "front" not in skip:  # by0 = -z1 -> +Z_cs2
        f = bm.faces.new((v000, v100, v101, v001))
        _assign_quad_uv(f, uv_layer, r_front, tx, ty)
    if "back" not in skip:  # by1 = -z0 -> -Z_cs2
        f = bm.faces.new((v110, v010, v011, v111))
        _assign_quad_uv(f, uv_layer, r_front, tx, ty)


def add_cs2_strut(
    bm: bmesh.types.BMesh,
    uv_layer,
    p_a_cs2: Tuple[float, float, float],
    p_b_cs2: Tuple[float, float, float],
    radius_y: float,
    radius_t: float,
    rect: UVRect,
) -> None:
    """Create a 4-sided rectangular steel strut connecting two CS2 points."""
    a = Vector(bspecs.cs2_to_blender(*p_a_cs2))
    b = Vector(bspecs.cs2_to_blender(*p_b_cs2))
    d = b - a
    if d.length < 1e-4:
        return
    d.normalize()
    up = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = d.cross(up).normalized() * radius_t
    v = u.cross(d).normalized() * radius_y

    r0 = [bm.verts.new(a - u - v), bm.verts.new(a + u - v), bm.verts.new(a + u + v), bm.verts.new(a - u + v)]
    r1 = [bm.verts.new(b - u - v), bm.verts.new(b + u - v), bm.verts.new(b + u + v), bm.verts.new(b - u + v)]
    for i in range(4):
        j = (i + 1) % 4
        f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
        _assign_quad_uv(f, uv_layer, rect)
    f_start = bm.faces.new((r0[3], r0[2], r0[1], r0[0]))
    _assign_quad_uv(f_start, uv_layer, rect)
    f_end = bm.faces.new((r1[0], r1[1], r1[2], r1[3]))
    _assign_quad_uv(f_end, uv_layer, rect)


def add_cs2_slanted_elliptical_shell(
    bm: bmesh.types.BMesh,
    uv_layer,
    x_min_fn,
    x_max_fn,
    theta_vals: Sequence[float],
    z_mid: float,
    y_mid: float,
    rz_in: float,
    ry_in: float,
    rz_out: float,
    ry_out: float,
    zone_rect_fn,
    rect_end: UVRect,
    rect_inner: UVRect,
    skylight_rect: UVRect | None = None,
    skip_inner: bool = False,
    skip_caps: bool = False,
) -> None:
    """Build a curved elliptical tubular shell with per-vertex slanted end X cuts and optional inner/cap culling."""
    n = len(theta_vals)
    ring_l_out, ring_l_in, ring_r_out, ring_r_in = [], [], [], []
    xl_out_v, xr_out_v, xl_in_v, xr_in_v = [], [], [], []
    for th in theta_vals:
        s = math.sin(th)
        c = math.cos(th)
        zo, yo = z_mid + rz_out * s, y_mid + ry_out * c
        zi, yi = z_mid + rz_in * s, y_mid + ry_in * c
        xl_o, xr_o = x_min_fn(yo, zo), x_max_fn(yo, zo)
        xl_i, xr_i = x_min_fn(yi, zi), x_max_fn(yi, zi)
        xl_out_v.append(xl_o)
        xr_out_v.append(xr_o)
        xl_in_v.append(xl_i)
        xr_in_v.append(xr_i)
        ring_l_out.append(bm.verts.new(bspecs.cs2_to_blender(xl_o, yo, zo)))
        ring_l_in.append(bm.verts.new(bspecs.cs2_to_blender(xl_i, yi, zi)))
        ring_r_out.append(bm.verts.new(bspecs.cs2_to_blender(xr_o, yo, zo)))
        ring_r_in.append(bm.verts.new(bspecs.cs2_to_blender(xr_i, yi, zi)))

    def _u_metric(xv: float) -> float:
        return min(1.0, max(0.0, (xv + 78.0) / 156.0))

    for i in range(n - 1):
        th_mid = 0.5 * (theta_vals[i] + theta_vals[i + 1])
        r_outer, r_in_override = zone_rect_fn(th_mid)
        r_in = r_in_override if r_in_override is not None else rect_inner
        v0, v1 = i / (n - 1), (i + 1) / (n - 1)

        f_out = bm.faces.new((ring_l_out[i], ring_r_out[i], ring_r_out[i + 1], ring_l_out[i + 1]))
        uvs_out = [(_u_metric(xl_out_v[i]), v0), (_u_metric(xr_out_v[i]), v0), (_u_metric(xr_out_v[i + 1]), v1), (_u_metric(xl_out_v[i + 1]), v1)]
        for lp, (uu, vv) in zip(f_out.loops, uvs_out):
            mu, mv = r_outer.map_uv(uu, vv)
            lp[uv_layer].uv = (min(0.999, max(0.001, mu)), min(0.999, max(0.001, mv)))

        if not skip_inner:
            f_in = bm.faces.new((ring_l_in[i], ring_l_in[i + 1], ring_r_in[i + 1], ring_r_in[i]))
            uvs_in = [(_u_metric(xl_in_v[i]), v0), (_u_metric(xl_in_v[i + 1]), v1), (_u_metric(xr_in_v[i + 1]), v1), (_u_metric(xr_in_v[i]), v0)]
            for lp, (uu, vv) in zip(f_in.loops, uvs_in):
                mu, mv = r_in.map_uv(uu, vv)
                lp[uv_layer].uv = (min(0.999, max(0.001, mu)), min(0.999, max(0.001, mv)))

        f_e0 = bm.faces.new((ring_l_in[i], ring_l_out[i], ring_l_out[i + 1], ring_l_in[i + 1]))
        _assign_quad_uv(f_e0, uv_layer, rect_end)
        f_e1 = bm.faces.new((ring_r_in[i], ring_r_in[i + 1], ring_r_out[i + 1], ring_r_out[i]))
        _assign_quad_uv(f_e1, uv_layer, rect_end)

    if not skip_caps:
        f_cap0 = bm.faces.new((ring_l_in[0], ring_r_in[0], ring_r_out[0], ring_l_out[0]))
        _assign_quad_uv(f_cap0, uv_layer, rect_end)
        f_cap1 = bm.faces.new((ring_l_in[-1], ring_l_out[-1], ring_r_out[-1], ring_r_in[-1]))
        _assign_quad_uv(f_cap1, uv_layer, rect_end)


def add_cs2_wedge_rib(
    bm: bmesh.types.BMesh,
    uv_layer,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1_outer: float,
    rect: UVRect,
) -> None:
    """Create a tapered architectural fin/louver prism box."""
    add_cs2_box(bm, uv_layer, x0, x1, y0, y1, z0, z1_outer, rect)


# ==============================================================================
# True 3D Extruded & Beveled Official SMT Logo + Italic Bold 'SMT' Letters
# ==============================================================================
def _add_extruded_poly_2d(
    bm: bmesh.types.BMesh,
    uv_layer,
    poly_2d: Sequence[Tuple[float, float]],
    center_x: float,
    center_y: float,
    wall_z: float,
    facing_sign: float,
    depth: float,
    bevel: float,
    rect: UVRect,
) -> None:
    """Extrude a clean 2D contour from wall_z outward by `facing_sign * depth` with a subtle chamfer bevel.
    `poly_2d` is ordered Counter-Clockwise (CCW) in right-handed (X_cs2, Y_cs2) facing +Z_cs2;
    handles arbitrary convex or concave ribbons cleanly by pairing upper/lower spline stations when convex/quad-like,
    or via mathutils.geometry.tessellate_polygon for general loops.
    """
    from mathutils.geometry import tessellate_polygon

    n = len(poly_2d)
    if n < 3:
        return

    # Compute 2D centroid for clean subtle chamfer inset on front face
    cx_2d = sum(p[0] for p in poly_2d) / n
    cy_2d = sum(p[1] for p in poly_2d) / n

    # Convert to Blender 3D vertices: base on wall_z, front at wall_z + facing_sign * depth
    z_base = wall_z
    z_mid = wall_z + facing_sign * (depth - bevel)
    z_front = wall_z + facing_sign * depth

    base_v = []
    front_v = []
    for px, py in poly_2d:
        bx_w, by_w = center_x + px, center_y + py
        # Slight inward inset toward local segment center for front bevel
        dx, dy = cx_2d - px, cy_2d - py
        d_len = math.hypot(dx, dy)
        in_x = px + (dx / d_len) * min(bevel, d_len * 0.25) if d_len > 1e-4 else px
        in_y = py + (dy / d_len) * min(bevel, d_len * 0.25) if d_len > 1e-4 else py
        base_v.append(bm.verts.new(bspecs.cs2_to_blender(bx_w, by_w, z_base)))
        front_v.append(bm.verts.new(bspecs.cs2_to_blender(center_x + in_x, center_y + in_y, z_front)))

    # Side walls (CCW loop -> outward side normals!)
    for i in range(n):
        j = (i + 1) % n
        if facing_sign > 0:
            f = bm.faces.new((base_v[i], base_v[j], front_v[j], front_v[i]))
        else:
            f = bm.faces.new((base_v[j], base_v[i], front_v[i], front_v[j]))
        if f.calc_area() > 1e-7:
            _assign_quad_uv(f, uv_layer, rect)

    # Tessellate front face using Blender's built-in earcut tessellator
    loop_vec = [Vector((p[0], p[1], 0.0)) for p in poly_2d]
    tris = tessellate_polygon([loop_vec])
    for tri in tris:
        i0, i1, i2 = tri
        # Check signed area in (x_cs2, y_cs2) plane to guarantee outward normal along facing_sign * +Z_cs2
        ax, ay = poly_2d[i0]
        bx, by = poly_2d[i1]
        cx_, cy_ = poly_2d[i2]
        cross = (bx - ax) * (cy_ - ay) - (by - ay) * (cx_ - ax)
        want_ccw = facing_sign > 0
        # Remember cs2_to_blender flips determinant (-1), so let's verify triangle normal vs facing_sign!
        va, vb, vc = front_v[i0], front_v[i1], front_v[i2]
        e1 = vb.co - va.co
        e2 = vc.co - va.co
        norm_bl = e1.cross(e2)
        # +Z_cs2 is -Y_bl; -Z_cs2 is +Y_bl
        target_y_sign = -1.0 if want_ccw else 1.0
        verts_tri = (va, vb, vc) if (norm_bl.y * target_y_sign) > 0 else (va, vc, vb)
        try:
            ft = bm.faces.new(verts_tri)
            if ft.calc_area() > 1e-7:
                for lp in ft.loops:
                    mu, mv = rect.map_uv(0.5, 0.5)
                    lp[uv_layer].uv = (mu, mv)
        except ValueError:
            pass


def _add_smt_3d_logo(
    bm: bmesh.types.BMesh,
    uv_layer,
    center_x: float,
    center_y: float,
    wall_z: float,
    facing_sign: float,
    width: float,
    rect_logo: UVRect,
) -> None:
    """Mount low-poly 3D extruded official Shanghai Maglev Logo (exact dual crescent + italic bold 'SMT')."""
    # Exact proportions measured from official SMT logo (aspect = 1.733):
    # u in [0..1] -> px = (u - 0.50) * 1.733, v in [0..1] -> py = (v - 0.50)
    s = width / 1.733
    depth = 0.12
    bevel = 0.018
    lx_dir = -facing_sign

    def map_uv_pts(uv_pts: Sequence[Tuple[float, float]]) -> List[Tuple[float, float]]:
        return [(lx_dir * ((u - 0.50) * 1.733) * s, (v - 0.50) * s) for u, v in uv_pts]

    # 1. Upper Tapered Orbital Crescent Arc (sharp needle at u=0.255 -> ~19-deg diagonal '/' cut at u=0.960..0.995)
    upper_uv = [
        (0.255, 0.785), (0.350, 0.842), (0.470, 0.896), (0.610, 0.938), (0.760, 0.960), (0.890, 0.966), (0.995, 0.962),
        (0.960, 0.784), (0.830, 0.816), (0.680, 0.832), (0.530, 0.836), (0.390, 0.816), (0.310, 0.798),
    ]
    _add_extruded_poly_2d(
        bm, uv_layer, map_uv_pts(upper_uv),
        center_x, center_y, wall_z, facing_sign, depth, bevel, rect_logo,
    )

    # 2. Lower Sweeping C-Shaped Crescent Ribbon (graceful hollow C-hook -> sharp needle tip at u=0.265, v=0.288)
    lower_uv = [
        # Left outer streamlined nose wrap -> upper crest -> collinear ~19-deg '/' right cut
        (0.010, 0.515), (0.038, 0.608), (0.092, 0.658), (0.175, 0.700), (0.285, 0.735),
        (0.425, 0.757), (0.585, 0.759), (0.745, 0.742), (0.875, 0.716), (0.943, 0.698),
        (0.889, 0.422),
        # Smooth concave bottom sweep & open inner C-belly -> delicate bottom-left needle tail
        (0.795, 0.462), (0.665, 0.504), (0.520, 0.536), (0.375, 0.556), (0.250, 0.558),
        (0.155, 0.542), (0.104, 0.500), (0.098, 0.448), (0.128, 0.394), (0.178, 0.350),
        (0.265, 0.288),
        # Lower outer nose edge returning smoothly up to leftmost apex
        (0.185, 0.320), (0.115, 0.364), (0.055, 0.415), (0.014, 0.470),
    ]
    _add_extruded_poly_2d(
        bm, uv_layer, map_uv_pts(lower_uv),
        center_x, center_y, wall_z, facing_sign, depth, bevel, rect_logo,
    )

    # 3. Bold Wide Forward-Italic 'SMT' 3D Letters (u in [0.468..0.930], v in [0.034..0.241])
    # Optimized low-poly: resolution_u=2, bevel=0.0, and strip invisible wall-flush back faces!
    font_path = r"C:\Windows\Fonts\arialbd.ttf"
    curve = bpy.data.curves.new(name="SMT_Logo_TextCurve", type="FONT")
    curve.body = "SMT"
    curve.align_x = "RIGHT"
    curve.align_y = "BOTTOM"
    curve.size = 0.295 * s
    curve.space_character = 1.08
    curve.extrude = depth * 0.45
    curve.bevel_depth = 0.0
    curve.resolution_u = 2
    if os.path.isfile(font_path):
        curve.font = bpy.data.fonts.load(font_path, check_existing=True)

    txt_obj = bpy.data.objects.new("SMT_Logo_Temp", curve)
    bpy.context.collection.objects.link(txt_obj)
    bpy.ops.object.select_all(action="DESELECT")
    txt_obj.select_set(True)
    bpy.context.view_layer.objects.active = txt_obj
    bpy.ops.object.convert(target="MESH")

    bm_t = bmesh.new()
    bm_t.from_mesh(txt_obj.data)
    bmesh.ops.remove_doubles(bm_t, verts=bm_t.verts[:], dist=0.0025)
    bmesh.ops.dissolve_degenerate(bm_t, edges=bm_t.edges[:], dist=0.0025)
    bm_t.normal_update()
    # Delete invisible back faces resting against wall (normal.z < -0.95) & tiny slivers
    cull_t = [f for f in bm_t.faces if f.normal.z < -0.95 or f.calc_area() <= 1e-6]
    if cull_t:
        bmesh.ops.delete(bm_t, geom=cull_t, context="FACES")

    shear = math.tan(math.radians(20.0))
    bm_t.verts.ensure_lookup_table()
    v_map: Dict[int, bmesh.types.BMVert] = {}
    right_target_px = (0.930 - 0.50) * 1.733 * s
    bot_target_py = (0.036 - 0.50) * s
    for v in bm_t.verts:
        lx = v.co.x * 1.22 + shear * v.co.y + right_target_px
        ly = v.co.y + bot_target_py
        lz_extrude = max(0.0, v.co.z + depth * 0.45)
        v_map[v.index] = bm.verts.new(
            bspecs.cs2_to_blender(center_x + lx_dir * lx, center_y + ly, wall_z + facing_sign * lz_extrude)
        )

    flip_winding = facing_sign < 0
    for f in bm_t.faces:
        vs = [v_map[v.index] for v in f.verts]
        if flip_winding:
            vs = list(reversed(vs))
        if len(set(vs)) < 3:
            continue
        try:
            nf = bm.faces.new(vs)
            if nf.calc_area() <= 1e-7:
                bm.faces.remove(nf)
            else:
                mu, mv = rect_logo.map_uv(0.5, 0.5)
                for lp in nf.loops:
                    lp[uv_layer].uv = (mu, mv)
        except ValueError:
            pass

    bm_t.free()
    mesh_data = txt_obj.data
    bpy.data.objects.remove(txt_obj, do_unlink=True)
    bpy.data.meshes.remove(mesh_data, do_unlink=True)


# ==============================================================================
# 1. SMTStation (Real Longyang Road Elliptical Shell + 45-deg Visor + Concourse)
# ==============================================================================
def build_station_mesh(lod_level: int, mat: bpy.types.Material, name: str) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    atlas = bspecs.STATION_UV_ATLAS

    # --- A. Recessed Ground & Mezzanine Concourse Podium (narrower than overhanging shell belly) ---
    hx = bspecs.STATION_HALL_X_HALF       # 38.0 m
    hz0, hz1 = bspecs.STATION_HALL_Z_MIN, bspecs.STATION_HALL_Z_MAX  # -15.8 .. +12.6
    hy = bspecs.STATION_HALL_ROOF_Y       # 8.60 m

    # Granite urban apron plinth (-0.30 .. +0.35 m) + projected street entrance plaza landing (flush from hz1+2.4, ZERO Z-fighting!)
    add_cs2_box(bm, uv_layer, -hx - 2.0, hx + 2.0, -0.30, 0.35, hz0 - 1.8, hz1 + 2.4, atlas["conc_pier"], atlas["plat_deck"], skip_bottom=True)
    add_cs2_box(bm, uv_layer, -17.0, 17.0, -0.30, 0.35, hz1 + 2.4, hz1 + 6.6, atlas["conc_pier"], atlas["plat_deck"], skip_faces={"bottom", "back"})

    if lod_level == 0:
        # Modular ~9 m lower glazed concourse bays along [-36..+36] (crisp vertical mullions, no horizontal stretch!)
        for xb in range(-36, 36, 9):
            add_cs2_box(bm, uv_layer, xb, xb + 9.0, 0.35, 4.40, hz0 + 1.4, hz1 - 1.6, atlas["glass_curtain"], skip_faces={"bottom", "top", "px", "nx"})
        # Perimeter silver structural colonnade columns: keep center front clear for Atrium Pavilion!
        for xc in (-36, -27, -18, 18, 27, 36):
            add_cs2_box(bm, uv_layer, xc - 0.42, xc + 0.42, 0.35, hy - 0.1, hz1 - 0.55, hz1 + 0.15, atlas["arch_steel"], skip_faces={"bottom", "top"})
        for xc in range(-36, 37, 9):
            add_cs2_box(bm, uv_layer, xc - 0.42, xc + 0.42, 0.35, hy - 0.1, hz0 - 0.15, hz0 + 0.55, atlas["arch_steel"], skip_faces={"bottom", "top"})
        # Mezzanine warm-grey architectural cladding band (Y = 4.40..8.60) + modular glazed strip (5.3..7.2)
        add_cs2_box(bm, uv_layer, -hx, hx, 4.40, 5.30, hz0, hz1, atlas["podium_panel"], skip_faces={"top"})
        for xb in range(-36, 36, 9):
            add_cs2_box(bm, uv_layer, xb, xb + 9.0, 5.30, 7.20, hz0 + 0.35, hz1 - 0.35, atlas["glass_curtain"], skip_faces={"bottom", "top", "px", "nx"})
        add_cs2_box(bm, uv_layer, -hx, hx, 7.20, hy, hz0, hz1, atlas["podium_panel"], skip_faces={"bottom"})

        # --- Projected Modern Glass-Curtain Main Entrance Atrium Pavilion on Street-Facing +Z_cs2 ---
        ez0, ez1 = hz1, hz1 + 3.80  # +12.60 .. +16.40
        for bx0, bx1 in ((-15.5, -7.75), (-7.75, 0.0), (0.0, 7.75), (7.75, 15.5)):
            sf = {"bottom", "top", "back"}
            if bx0 > -15.5:
                sf.add("nx")
            if bx1 < 15.5:
                sf.add("px")
            add_cs2_box(bm, uv_layer, bx0, bx1, 0.35, 5.95, ez0, ez1, atlas["glass_curtain"], skip_faces=sf)
        # Slender silver steel bay mullions & entrance atrium roof slab (strictly Y <= 6.20, clear under elevated structure)
        for mx in (-15.5, -7.75, 7.75, 15.5):
            add_cs2_box(bm, uv_layer, mx - 0.25, mx + 0.25, 0.35, 5.95, ez1 - 0.15, ez1 + 0.18, atlas["arch_steel"], skip_faces={"bottom", "top", "back"})
        add_cs2_box(bm, uv_layer, -15.8, 15.8, 5.95, 6.20, ez0, ez1 + 0.20, atlas["podium_panel"], atlas["podium_panel"], skip_faces={"back"})
        # Recessed dark-framed main entrance double portal + cantilevered marquee + WE-ready blank fascia
        add_cs2_box(bm, uv_layer, -6.5, 6.5, 0.35, 3.60, ez1 - 0.05, ez1 + 0.12, atlas["glass_curtain"], skip_faces={"bottom", "back"})
        add_cs2_box(bm, uv_layer, -12.5, 12.5, 3.90, 4.35, ez1, ez1 + 2.60, atlas["arch_steel"], atlas["podium_panel"], skip_faces={"back"})
        add_cs2_box(bm, uv_layer, -9.5, 9.5, 4.65, 5.95, ez1, ez1 + 0.28, atlas["arch_steel"], atlas["podium_panel"], skip_faces={"back"})
    else:
        add_cs2_box(bm, uv_layer, -hx, hx, 0.35, hy, hz0, hz1, atlas["glass_curtain"] if lod_level == 1 else atlas["podium_panel"], atlas["podium_panel"], skip_bottom=True)
        add_cs2_box(bm, uv_layer, -15.5, 15.5, 0.35, 6.20, hz1, hz1 + 3.80, atlas["glass_curtain"] if lod_level == 1 else atlas["podium_panel"], atlas["podium_panel"], skip_faces={"bottom", "back"})

    # --- B. Twin Hammerhead Concrete End Piers & Viaduct Support Crossbeams (Y <= 9.35) ---
    pier_xs = (-66.0, -52.0, -38.0, -24.0, -10.0, 4.0, 18.0, 32.0, 46.0, 60.0) if lod_level < 2 else (-64.0, -38.0, 38.0, 64.0)
    for xp in pier_xs:
        add_cs2_box(bm, uv_layer, xp - 0.90, xp + 0.90, 8.20, 9.35, -18.40, 14.60, atlas["conc_pier"])
        if abs(xp) > hx - 1.5:
            # Signature hammerhead concrete shafts + wide pier capitals under dual track pairs
            for zp in (-9.777, 5.744):
                add_cs2_box(bm, uv_layer, xp - 0.80, xp + 0.80, -0.35, 7.20, zp - 1.35, zp + 1.35, atlas["conc_pier"], skip_faces={"bottom", "top"})
                if lod_level == 0:
                    add_cs2_box(bm, uv_layer, xp - 0.95, xp + 0.95, 7.20, 8.25, zp - 3.20, zp + 3.20, atlas["conc_pier"], skip_faces={"top"})

    # --- C. Three Elevated Platforms (Y in [9.35, 10.85], strictly outside 4 track Z-corridors) ---
    x_plat = bspecs.STATION_CORE_HALF_LEN
    for idx, (pz0, pz1) in enumerate(bspecs.STATION_PLATFORMS_Z):
        add_cs2_box(
            bm, uv_layer,
            -x_plat, x_plat,
            bspecs.STATION_PLATFORM_BOT_Y, bspecs.STATION_PLATFORM_TOP_Y,
            pz0, pz1,
            atlas["conc_pier"], atlas["plat_deck"], atlas["conc_pier"],
        )
        # Escalator circulation shaft under platforms (strictly inside platform Z bands -> 0 track hits)
        if lod_level == 0:
            for ex0, ex1 in ((-22.0, -14.0), (14.0, 22.0)):
                z_mid_p = 0.5 * (pz0 + pz1)
                add_cs2_box(bm, uv_layer, ex0, ex1, hy - 0.05, 10.85, z_mid_p - 1.4, z_mid_p + 1.4, atlas["arch_steel"], skip_faces={"bottom", "top"})
                # Glowing platform-level glass hood removed per user request (2026-12-19)

    # --- D. Longyang Flattened-Elliptical Tubular Shell with 45-deg Slanted Ends ---
    # Cross-section geometry mathematically guaranteed OUTSIDE all platforms & track corridors:
    # Center (Z_mid=-1.90, Y_mid=12.40), R_z_in=19.60, R_y_in=8.10; R_z_out=20.25, R_y_out=8.75.
    z_mid = -1.90
    y_mid = 12.40
    rz_in, ry_in = 19.60, 8.10
    rz_out, ry_out = 20.25, 8.75
    max_theta = math.radians(112.0)  # Terminates at Y_in ~ 9.37 m, Z_in = [-20.07, +16.27] (outside platforms!)
    n_arc = 22 if lod_level == 0 else (10 if lod_level == 1 else 6)
    thetas = [-max_theta + (2.0 * max_theta) * (i / n_arc) for i in range(n_arc + 1)]

    def x_left_end(y_v: float, _z: float) -> float:
        return -(66.5 + 0.72 * max(0.0, y_v - 8.6))

    def x_right_end(y_v: float, _z: float) -> float:
        return 66.5 + 0.72 * max(0.0, y_v - 8.6)

    def station_zone_rect(th_mid: float) -> Tuple[UVRect, UVRect | None]:
        deg = abs(math.degrees(th_mid))
        # Unified single-color cool silver-green ("磁浮绿") roof + louvered flanks (NO two-tone center strip!)
        if 68.0 <= deg < 100.0:
            return atlas["flank_louver"], None
        return atlas["shell_metal"], None

    add_cs2_slanted_elliptical_shell(
        bm, uv_layer,
        x_left_end, x_right_end,
        thetas, z_mid, y_mid,
        rz_in, ry_in, rz_out, ry_out,
        zone_rect_fn=station_zone_rect,
        rect_end=atlas["arch_steel"],
        rect_inner=atlas["inner_teal"],
    )

    # Under-platform curved belly transition connecting shell eaves (Y ~ 9.37, Z = -20.07/+16.27) back to concourse
    # Strictly at Y in [8.55, 9.35] so NEVER touches platforms or tracks!
    add_cs2_box(bm, uv_layer, -66.5, 66.5, 8.55, 9.35, -20.20, -15.75, atlas["shell_metal"])
    add_cs2_box(bm, uv_layer, -66.5, 66.5, 8.55, 9.35, 12.55, 16.40, atlas["shell_metal"])

    if lod_level == 0:
        # 1. Open White/Silver Structural Steel Lattice Visor projecting off BOTH 45-deg ends!
        for sign_end in (-1.0, 1.0):
            for rib_off in (1.25, 2.75):
                rib_th = [math.radians(-78.0 + 156.0 * (i / 14)) for i in range(15)]
                def rx_fn(y_v: float, _z: float, s_e=sign_end, off=rib_off) -> float:
                    return s_e * (66.5 + 0.72 * max(0.0, y_v - 8.6) + off)
                add_cs2_slanted_elliptical_shell(
                    bm, uv_layer,
                    lambda y_v, z_v: rx_fn(y_v, z_v) - 0.16,
                    lambda y_v, z_v: rx_fn(y_v, z_v) + 0.16,
                    rib_th, z_mid, y_mid,
                    rz_in + 0.10, ry_in + 0.10, rz_out + 0.12, ry_out + 0.12,
                    zone_rect_fn=lambda _t: (atlas["arch_steel"], atlas["arch_steel"]),
                    rect_end=atlas["arch_steel"],
                    rect_inner=atlas["arch_steel"],
                )
            # Transverse open lattice struts linking shell edge -> Rib 1 -> Rib 2
            for k in range(13):
                th_k = math.radians(-72.0 + 144.0 * (k / 12))
                sk, ck = math.sin(th_k), math.cos(th_k)
                zk = z_mid + (rz_out - 0.18) * sk
                yk = y_mid + (ry_out - 0.18) * ck
                x_base = sign_end * (66.5 + 0.72 * max(0.0, yk - 8.6))
                x_tip = x_base + sign_end * 2.85
                add_cs2_strut(bm, uv_layer, (x_base, yk, zk), (x_tip, yk, zk), 0.14, 0.14, atlas["arch_steel"])

        # 2. 3D Exterior Flank Louver Fin Ledges along both curved side walls (cull inner wall-flush face)
        for th_fin_deg in (-94.0, -84.0, -74.0, 74.0, 84.0, 94.0):
            th_f = math.radians(th_fin_deg)
            zf = z_mid + rz_out * math.sin(th_f)
            yf = y_mid + ry_out * math.cos(th_f)
            x_lim = 66.0 + 0.72 * max(0.0, yf - 8.6)
            dz_sign = 1.0 if th_fin_deg > 0 else -1.0
            add_cs2_box(
                bm, uv_layer, -x_lim, x_lim, yf - 0.12, yf + 0.12,
                min(zf, zf + dz_sign * 0.36), max(zf, zf + dz_sign * 0.36),
                atlas["arch_steel"],
                skip_faces={"back"} if dz_sign > 0 else {"front"},
            )

        # 3. Structural Steel Elliptical Ring Ribs along main shell exterior (cull buried inner face & end caps)
        rib_th_full = [-max_theta + (2.0 * max_theta) * (i / 14) for i in range(15)]
        for xr in (-52.0, -34.0, -16.0, 0.0, 16.0, 34.0, 52.0):
            add_cs2_slanted_elliptical_shell(
                bm, uv_layer,
                lambda _y, _z, x0=xr - 0.24: x0,
                lambda _y, _z, x1=xr + 0.24: x1,
                rib_th_full, z_mid, y_mid,
                rz_out - 0.05, ry_out - 0.05, rz_out + 0.35, ry_out + 0.35,
                zone_rect_fn=lambda _t: (atlas["arch_steel"], atlas["arch_steel"]),
                rect_end=atlas["arch_steel"],
                rect_inner=atlas["arch_steel"],
                skip_inner=True,
                skip_caps=True,
            )

    return _finalize_bm(bm, name, mat, sharp_deg=35.0)


# ==============================================================================
# 2. SMTDepot (Real Shanghai Maglev Maintenance Base + 3D Extruded SMT Logo)
# ==============================================================================
def build_depot_mesh(lod_level: int, mat: bpy.types.Material, name: str) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    atlas = bspecs.DEPOT_UV_ATLAS

    hw = bspecs.DEPOT_HALF_WIDTH         # 12.60 m
    hb_hw = bspecs.DEPOT_HIGHBAY_HALF_W  # 10.40 m
    z_rear = bspecs.DEPOT_Z_REAR         # -82.00 m
    z_bay_end = bspecs.DEPOT_Z_BAY_END   # +59.40 m
    z_front = bspecs.DEPOT_Z_FRONT       # +64.20 m
    y_wing = bspecs.DEPOT_WING_EAVE_Y    # 8.40 m
    y_hall = bspecs.DEPOT_HALL_EAVE_Y    # 12.60 m
    y_admin = bspecs.DEPOT_ADMIN_ROOF_Y  # 14.40 m
    y_bay_top = bspecs.DEPOT_BAY_HEIGHT_Y  # 6.50 m
    x_bay_hw = bspecs.DEPOT_BAY_HALF_W   # 2.65 m

    # --- A. Sub-Grade Plinth (<= -0.26 under tracks) + Side Workshop Aprons (cull buried ground bottom faces) ---
    add_cs2_box(bm, uv_layer, -hw - 0.5, hw + 0.5, -0.60, -0.26, z_rear - 0.5, z_front + 0.5, atlas["conc_plinth"], atlas["depot_floor"], skip_bottom=True)
    add_cs2_box(bm, uv_layer, -hw, -7.85, -0.26, 0.05, z_rear, z_bay_end, atlas["conc_plinth"], atlas["depot_floor"], skip_bottom=True)
    add_cs2_box(bm, uv_layer, -2.75, 2.75, -0.26, 0.05, z_rear, z_bay_end, atlas["conc_plinth"], atlas["depot_floor"], skip_bottom=True)
    add_cs2_box(bm, uv_layer, 7.85, hw, -0.26, 0.05, z_rear, z_bay_end, atlas["conc_plinth"], atlas["depot_floor"], skip_bottom=True)

    # --- B. Flanking Lower 2-Story Workshop Wings (X in [-12.6..-10.4] & [+10.4..+12.6], Y <= 8.40) ---
    for sign_x in (-1.0, 1.0):
        wx0 = -hw if sign_x < 0 else hb_hw
        wx1 = -hb_hw if sign_x < 0 else hw
        # Lower concrete dado plinth (cull buried bottom & top)
        add_cs2_box(bm, uv_layer, wx0, wx1, 0.0, 1.40, z_rear + 4.0, z_bay_end, atlas["conc_plinth"], skip_faces={"bottom", "top", "front"})
        if lod_level == 0:
            # Stacked wall spandrels + recessed ribbon glass (cull internal hidden horizontal/front joints)
            add_cs2_box(bm, uv_layer, wx0, wx1, 1.40, 2.20, z_rear + 4.0, z_bay_end, atlas["white_panel"], skip_faces={"bottom", "front"})
            # Split recessed ribbon glass into clean 12 m modular bays all the way to z_bay_end (+59.4)
            in_x0 = wx0 + (0.25 if sign_x < 0 else 0.0)
            in_x1 = wx1 - (0.25 if sign_x > 0 else 0.0)
            for zp0 in range(-76, 60, 12):
                zp1 = min(zp0 + 11.72, z_bay_end)
                bz0 = max(z_rear + 4.2, zp0 + 0.28)
                if zp1 > bz0 + 0.5:
                    add_cs2_box(bm, uv_layer, in_x0, in_x1, 2.20, 4.20, bz0, zp1, atlas["ribbon_glass"], skip_faces={"bottom", "top", "front", "back"})
                    add_cs2_box(bm, uv_layer, in_x0, in_x1, 5.10, 7.10, bz0, zp1, atlas["ribbon_glass"], skip_faces={"bottom", "top", "front", "back"})
            add_cs2_box(bm, uv_layer, wx0, wx1, 4.20, 5.10, z_rear + 4.0, z_bay_end, atlas["white_panel"], skip_faces={"front"})
            add_cs2_box(bm, uv_layer, wx0, wx1, 7.10, y_wing - 0.35, z_rear + 4.0, z_bay_end, atlas["white_panel"], skip_faces={"top", "front"})
            # Structural wall pilasters dividing wing into bays (cull inner wall-flush face + bottom/top)
            pil_in = "px" if sign_x < 0 else "nx"
            for zp in range(-76, 60, 12):
                px0, px1 = (wx0 - 0.14, wx0 + 0.18) if sign_x < 0 else (wx1 - 0.18, wx1 + 0.14)
                add_cs2_box(bm, uv_layer, px0, px1, 0.0, y_wing, zp - 0.28, zp + 0.28, atlas["white_panel"], skip_faces={"bottom", "top", pil_in})
        else:
            add_cs2_box(bm, uv_layer, wx0, wx1, 1.40, y_wing - 0.35, z_rear + 4.0, z_bay_end, atlas["white_panel"], atlas["roof_blue"], skip_faces={"bottom", "top", "front"})

        # Muted teal-green parapet fascia band on side wings (Y = 8.05..8.40)
        add_cs2_box(bm, uv_layer, wx0 - 0.06, wx1 + 0.06, y_wing - 0.35, y_wing, z_rear + 4.0, z_bay_end, atlas["teal_fascia"], atlas["white_panel"], skip_faces={"bottom", "front"})

    # --- C. Central Tall High-Bay Hall (X in [-10.4, +10.4], Y up to 12.60, hollow over tracks!) ---
    for hx0, hx1 in ((-hb_hw, -hb_hw + 0.65), (hb_hw - 0.65, hb_hw)):
        add_cs2_box(bm, uv_layer, hx0, hx1, 8.40, y_hall - 0.45, z_rear, z_bay_end, atlas["fine_ribbed" if lod_level == 0 else "white_panel"], skip_faces={"bottom", "top", "front"})
        add_cs2_box(bm, uv_layer, hx0 - 0.05, hx1 + 0.05, y_hall - 0.45, y_hall, z_rear + 1.40, z_bay_end, atlas["teal_fascia"], skip_faces={"bottom", "front"})
    for hx0, hx1 in ((-hb_hw, -hb_hw + 0.65), (hb_hw - 0.65, hb_hw)):
        add_cs2_box(bm, uv_layer, hx0, hx1, 0.0, 8.40, z_rear, z_rear + 4.0, atlas["white_panel"], skip_faces={"bottom", "top"})

    if lod_level < 2:
        add_cs2_box(bm, uv_layer, -0.45, 0.45, 0.0, y_bay_top + 0.40, z_rear + 1.0, z_bay_end, atlas["conc_plinth"], skip_bottom=True)
        if lod_level == 0:
            add_cs2_box(bm, uv_layer, -2.55, -0.45, 2.00, 2.25, z_rear + 6.0, z_bay_end - 4.0, atlas["portal_door"], atlas["depot_floor"], skip_faces={"px"})
            add_cs2_box(bm, uv_layer, 0.45, 2.55, 2.00, 2.25, z_rear + 6.0, z_bay_end - 4.0, atlas["portal_door"], atlas["depot_floor"], skip_faces={"nx"})

    # Royal-Blue Ribbed Metal Roof Deck + Central Translucent Skylight Monitor
    add_cs2_box(bm, uv_layer, -hb_hw + 0.4, hb_hw - 0.4, 11.40, 12.15, z_rear + 0.4, z_bay_end, atlas["white_panel"], atlas["roof_blue"], skip_faces={"front"})
    add_cs2_box(bm, uv_layer, -3.4, 3.4, 12.15, 12.85, z_rear + 3.0, z_bay_end - 2.0, atlas["white_panel"], atlas["roof_blue"], skip_bottom=True)

    # --- D. Trackside Rear Twin Portal Wall (Z = -82.0 .. -80.4, 100% hollow tracks!) ---
    for px0, px1 in ((-hb_hw + 0.65, -5.30 - x_bay_hw), (-5.30 + x_bay_hw, 5.30 - x_bay_hw), (5.30 + x_bay_hw, hb_hw - 0.65)):
        add_cs2_box(bm, uv_layer, px0, px1, 0.0, y_bay_top, z_rear, z_rear + 1.40, atlas["white_panel"], skip_faces={"bottom", "top"})
    add_cs2_box(bm, uv_layer, -hb_hw + 0.65, hb_hw - 0.65, y_bay_top, y_hall - 0.45, z_rear, z_rear + 1.40, atlas["fine_ribbed" if lod_level == 0 else "white_panel"], skip_faces={"top"})
    add_cs2_box(bm, uv_layer, -hb_hw - 0.05, hb_hw + 0.05, y_hall - 0.45, y_hall, z_rear - 0.06, z_rear + 1.40, atlas["teal_fascia"], skip_faces={"bottom"})

    if lod_level == 0:
        for bx_c in bspecs.DEPOT_TRACK_XS:
            x_l, x_r = bx_c - x_bay_hw, bx_c + x_bay_hw
            add_cs2_box(bm, uv_layer, x_l - 0.35, x_l, 0.0, y_bay_top + 0.35, z_rear - 0.28, z_rear + 1.50, atlas["portal_door"], skip_faces={"bottom", "top", "nx"})
            add_cs2_box(bm, uv_layer, x_r, x_r + 0.35, 0.0, y_bay_top + 0.35, z_rear - 0.28, z_rear + 1.50, atlas["portal_door"], skip_faces={"bottom", "top", "px"})
            add_cs2_box(bm, uv_layer, x_l - 0.35, x_r + 0.35, y_bay_top, y_bay_top + 1.15, z_rear - 0.25, z_rear + 1.50, atlas["portal_door"])
        _add_smt_3d_logo(bm, uv_layer, center_x=0.0, center_y=9.95, wall_z=z_rear, facing_sign=-1.0, width=6.0, rect_logo=atlas["smt_logo"])

    # --- E. Road-Facing Front Control Headhouse Wing (Z in [+59.4, +64.2], strictly past +58.8 track end!) ---
    add_cs2_box(bm, uv_layer, -hw - 0.3, hw + 0.3, -0.30, 1.30, z_bay_end, z_front, atlas["conc_plinth"], skip_bottom=True)
    add_cs2_box(bm, uv_layer, -hw, hw, 1.30, y_admin - 0.50, z_bay_end, z_front, atlas["fine_ribbed" if lod_level == 0 else "white_panel"], atlas["roof_blue"], skip_faces={"bottom", "top"})
    add_cs2_box(bm, uv_layer, -hw - 0.12, hw + 0.12, y_admin - 0.50, y_admin, z_bay_end - 0.08, z_front + 0.12, atlas["teal_fascia"], atlas["white_panel"], skip_faces={"bottom"})

    if lod_level == 0:
        add_cs2_box(bm, uv_layer, -9.6, 9.6, 1.50, 3.90, z_front - 0.28, z_front + 0.06, atlas["ribbon_glass"], skip_faces={"back", "bottom", "top"})
        add_cs2_box(bm, uv_layer, -9.6, 9.6, 4.90, 7.50, z_front - 0.28, z_front + 0.06, atlas["ribbon_glass"], skip_faces={"back", "bottom", "top"})
        for mx in (-9.6, -4.8, 0.0, 4.8, 9.6):
            add_cs2_box(bm, uv_layer, mx - 0.12, mx + 0.12, 1.45, 7.55, z_front - 0.10, z_front + 0.16, atlas["portal_door"], skip_faces={"back", "bottom", "top"})
        add_cs2_box(bm, uv_layer, -6.4, 6.4, 3.85, 4.30, z_front, z_front + 2.30, atlas["portal_door"], atlas["white_panel"], skip_faces={"back"})
        _add_smt_3d_logo(bm, uv_layer, center_x=0.0, center_y=11.10, wall_z=z_front, facing_sign=1.0, width=7.2, rect_logo=atlas["smt_logo"])
    elif lod_level == 1:
        add_cs2_box(bm, uv_layer, -9.4, 9.4, 1.50, 7.50, z_front - 0.12, z_front + 0.08, atlas["ribbon_glass"], skip_faces={"back", "bottom", "top"})

    return _finalize_bm(bm, name, mat, sharp_deg=35.0)


# ==============================================================================
# CS2 settings.json & Preview Builder
# ==============================================================================
def write_building_settings_json(out_dir: str, asset_name: str) -> None:
    suffixes = ("BaseColor", "ControlMask", "Emissive", "MaskMap", "Normal")
    shared = [{"fileName": f"{asset_name}_{suf}.png", "lod": lod_tag} for lod_tag in ("LOD1", "LOD2") for suf in suffixes]
    data = {"importMode": "Default", "materialTemplate": "Default", "sharedAssets": shared}
    path = os.path.join(out_dir, "settings.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print(f"Wrote settings.json ({len(shared)} sharedAssets) -> {path}")


def _export_building_group(asset_name: str, builder_fn) -> None:
    out_dir = os.path.join(bspecs.BUILDING_EXPORT_ROOT, asset_name)
    os.makedirs(out_dir, exist_ok=True)
    for lod_level, obj_name, fname in (
        (0, asset_name, f"{asset_name}.fbx"),
        (1, f"{asset_name}_LOD1", f"{asset_name}_LOD1.fbx"),
        (2, f"{asset_name}_LOD2", f"{asset_name}_LOD2.fbx"),
    ):
        clear_scene()
        mat = create_clean_export_material(obj_name)
        obj = builder_fn(lod_level, mat, obj_name)
        tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
        fbx_path = os.path.join(out_dir, fname)
        export_single_fbx(obj, fbx_path)
        print(f"Exported {obj_name}: {tris} tris -> {fbx_path}")
    write_building_settings_json(out_dir, asset_name)


def _import_fbx_clean(filepath: str, mat: bpy.types.Material, loc=(0.0, 0.0, 0.0), rot_z: float = 0.0) -> bpy.types.Object:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=filepath)
    imported = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    rig = bpy.data.objects.new(f"Rig_{os.path.splitext(os.path.basename(filepath))[0]}", None)
    bpy.context.collection.objects.link(rig)
    rig.location = loc
    rig.rotation_euler = (0.0, 0.0, rot_z)
    for o in imported:
        o.parent = rig
        if o.data.materials:
            o.data.materials[0] = mat
        else:
            o.data.materials.append(mat)
    return imported[0]


def _append_ground_plane(size: float = 340.0) -> None:
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size)
    mesh = bpy.data.meshes.new("PreviewGround")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("PreviewGround", mesh)
    obj.location = (0.0, 0.0, -0.35)
    bpy.context.collection.objects.link(obj)
    mat = bpy.data.materials.new("PreviewGroundMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.16, 0.21, 0.14, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    obj.data.materials.append(mat)


def build_station_preview_blend() -> None:
    clear_scene()
    _append_ground_plane(340.0)
    st_dir = os.path.join(bspecs.BUILDING_EXPORT_ROOT, bspecs.STATION_ASSET_NAME)
    st_mat = create_cs2_preview_material("SMTStationPreviewMat", st_dir, bspecs.STATION_ASSET_NAME)
    build_station_mesh(0, st_mat, "SMTStation_Preview")

    tr_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    tr_mat = create_track_preview_material("SMTTrackPreviewMat", tr_dir, "SMTGuideway")
    for idx, z_cs2 in enumerate(bspecs.STATION_TRACK_ZS):
        for seg_x in (-64.0, 0.0, 64.0):
            gw = build_guideway_object(f"Guideway_T{idx}_{seg_x:+.0f}", 0, tr_mat)
            gw.rotation_euler = (0.0, 0.0, math.pi * 0.5)
            gw.location = bspecs.cs2_to_blender(seg_x, bspecs.STATION_TRACK_Y, z_cs2)

    end_fbx = os.path.join(TRAIN_EXPORT_ROOT, "SMTEndCar", "SMTEndCar.fbx")
    mid_fbx = os.path.join(TRAIN_EXPORT_ROOT, "SMTMidCar", "SMTMidCar.fbx")
    if os.path.isfile(end_fbx) and os.path.isfile(mid_fbx):
        end_mat = create_cs2_preview_material("SMTEndCarMat", os.path.join(TRAIN_EXPORT_ROOT, "SMTEndCar"), "SMTEndCar")
        mid_mat = create_cs2_preview_material("SMTMidCarMat", os.path.join(TRAIN_EXPORT_ROOT, "SMTMidCar"), "SMTMidCar")
        # Position streamlined nose peeking right out of the 45-deg slanted +X visor!
        bx, by, bz = bspecs.cs2_to_blender(56.0, bspecs.STATION_TRACK_Y + tspecs.GUIDEWAY_TOP_Z - 0.14, bspecs.STATION_TRACK_ZS[-1])
        _import_fbx_clean(mid_fbx, mid_mat, (bx + 26.0, by, bz), rot_z=-math.pi * 0.5)
        _import_fbx_clean(end_fbx, end_mat, (bx, by, bz), rot_z=-math.pi * 0.5)

    out_blend = os.path.join(PROJECT_ROOT, "blend", "SMT_Station_Preview.blend")
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)


def build_depot_preview_blend() -> None:
    clear_scene()
    _append_ground_plane(340.0)
    dp_dir = os.path.join(bspecs.BUILDING_EXPORT_ROOT, bspecs.DEPOT_ASSET_NAME)
    dp_mat = create_cs2_preview_material("SMTDepotPreviewMat", dp_dir, bspecs.DEPOT_ASSET_NAME)
    build_depot_mesh(0, dp_mat, "SMTDepot_Preview")

    tr_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    tr_mat = create_track_preview_material("SMTTrackPreviewMat", tr_dir, "SMTGuideway")
    for idx, x_cs2 in enumerate(bspecs.DEPOT_TRACK_XS):
        for seg_z in (-90.0, -26.0, 28.0):
            gw = build_guideway_object(f"DepotGuideway_T{idx}_{seg_z:+.0f}", 0, tr_mat)
            gw.location = bspecs.cs2_to_blender(x_cs2, 0.0, seg_z)

    end_fbx = os.path.join(TRAIN_EXPORT_ROOT, "SMTEndCar", "SMTEndCar.fbx")
    mid_fbx = os.path.join(TRAIN_EXPORT_ROOT, "SMTMidCar", "SMTMidCar.fbx")
    if os.path.isfile(end_fbx) and os.path.isfile(mid_fbx):
        end_mat = create_cs2_preview_material("SMTEndCarMat", os.path.join(TRAIN_EXPORT_ROOT, "SMTEndCar"), "SMTEndCar")
        mid_mat = create_cs2_preview_material("SMTMidCarMat", os.path.join(TRAIN_EXPORT_ROOT, "SMTMidCar"), "SMTMidCar")
        bx, by, bz = bspecs.cs2_to_blender(-5.30, tspecs.GUIDEWAY_TOP_Z - 0.14, -84.0)
        # rot_z = pi orients the streamlined nose outward toward -Z_cs2 (+Y_bl)!
        _import_fbx_clean(end_fbx, end_mat, (bx, by + 11.0, bz), rot_z=math.pi)
        _import_fbx_clean(mid_fbx, mid_mat, (bx, by - 14.5, bz), rot_z=math.pi)

    out_blend = os.path.join(PROJECT_ROOT, "blend", "SMT_Depot_Preview.blend")
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)


def main() -> None:
    _export_building_group(bspecs.STATION_ASSET_NAME, build_station_mesh)
    _export_building_group(bspecs.DEPOT_ASSET_NAME, build_depot_mesh)
    build_station_preview_blend()
    build_depot_preview_blend()
    print("All realistic Phase 2.2 building FBX exports and preview .blend scenes completed.")


if __name__ == "__main__":
    main()
