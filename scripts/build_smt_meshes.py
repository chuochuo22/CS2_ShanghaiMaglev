"""Build CS2-ready 3D meshes, LOD1, LOD2, and export FBX 2018 files in headless Blender 4.2."""

from __future__ import annotations

import json
import math
import os
import shutil
import sys
from typing import Dict, List, Optional, Tuple

import bpy
import bmesh
from mathutils import Matrix, Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as specs


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def create_clean_export_material(name: str) -> bpy.types.Material:
    """Create a clean, node-free Blender material named identically to the mesh for CS2 FBX import."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = False
    return mat


def create_cs2_preview_material(name: str, tex_dir: str, prefix: str) -> bpy.types.Material:
    """Create a Cycles-compatible Principled BSDF material driven by CS2 textures."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (250, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def load_tex(suffix: str, non_color: bool = False) -> Optional[bpy.types.Image]:
        path = os.path.join(tex_dir, f"{prefix}_{suffix}.png")
        if not os.path.exists(path):
            return None
        img = bpy.data.images.load(path, check_existing=True)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        return img

    # BaseColor
    bc_img = load_tex("BaseColor", non_color=False)
    if bc_img:
        tex_bc = nt.nodes.new("ShaderNodeTexImage")
        tex_bc.image = bc_img
        tex_bc.location = (-350, 320)
        nt.links.new(tex_bc.outputs["Color"], bsdf.inputs["Base Color"])

    # MaskMap: R=Metallic, G=Coat Weight, A=Glossiness -> Roughness = 1 - Glossiness
    mm_img = load_tex("MaskMap", non_color=True)
    if mm_img:
        tex_mm = nt.nodes.new("ShaderNodeTexImage")
        tex_mm.image = mm_img
        tex_mm.location = (-350, 40)

        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-80, 60)
        nt.links.new(tex_mm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Red"], bsdf.inputs["Metallic"])
        if "Coat Weight" in bsdf.inputs:
            nt.links.new(sep.outputs["Green"], bsdf.inputs["Coat Weight"])

        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        inv.location = (-80, -100)
        nt.links.new(tex_mm.outputs["Alpha"], inv.inputs[1])
        nt.links.new(inv.outputs["Value"], bsdf.inputs["Roughness"])

    # Normal (OpenGL)
    nm_img = load_tex("Normal", non_color=True)
    if nm_img:
        tex_nm = nt.nodes.new("ShaderNodeTexImage")
        tex_nm.image = nm_img
        tex_nm.location = (-350, -260)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-40, -260)
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(tex_nm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    # Emissive
    em_img = load_tex("Emissive", non_color=False)
    if em_img:
        tex_em = nt.nodes.new("ShaderNodeTexImage")
        tex_em.image = em_img
        tex_em.location = (-350, -540)
        if "Emission Color" in bsdf.inputs:
            nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 0.0  # toggled in night preview

    return mat


def get_stations(is_end_car: bool, lod_level: int) -> List[Tuple[str, float]]:
    """
    Return ordered stations from front (-Y) to rear (+Y).
    Each entry is (kind, value) where kind in {"nose", "body", "bevel", "bellows"}:
      - "nose":    value is t_nose in [1.0 .. 0.0] (END_NOSE_START_Y = -9.80)
      - "body":    value is constant-section longitudinal Y
      - "bevel":   value is chamfered end-frame bulkhead Y just before recessed bellows
      - "bellows": value is recessed narrowed accordion gangway Y
    """
    g = specs.GANGWAY_DEPTH
    if is_end_car:
        half = specs.END_HALF_LEN
        if lod_level == 0:
            nose_us = [1.00, 0.985, 0.95, 0.90, 0.84, 0.77, 0.70, 0.62, 0.54, 0.45, 0.36, 0.27, 0.18, 0.09, 0.00]
            body_ys = [2.30, half - g]
            return (
                [("nose", u) for u in nose_us]
                + [("body", y) for y in body_ys]
                + [("bevel", half - g + 0.03), ("bellows", half - g + 0.04), ("bellows", half)]
            )
        elif lod_level == 1:
            nose_us = [1.00, 0.84, 0.62, 0.36, 0.00]
            body_ys = [half - g]
            return (
                [("nose", u) for u in nose_us]
                + [("body", y) for y in body_ys]
                + [("bellows", half - g + 0.03), ("bellows", half)]
            )
        else:  # LOD2
            nose_us = [1.00, 0.84, 0.36, 0.00]
            body_ys = [half - g]
            return [("nose", u) for u in nose_us] + [("body", y) for y in body_ys] + [("bellows", half)]
    else:
        half = specs.MID_HALF_LEN
        if lod_level == 0:
            body_ys = [-half + g, 0.0, half - g]
            return (
                [("bellows", -half), ("bellows", -half + g - 0.04), ("bevel", -half + g - 0.03)]
                + [("body", y) for y in body_ys]
                + [("bevel", half - g + 0.03), ("bellows", half - g + 0.04), ("bellows", half)]
            )
        elif lod_level == 1:
            body_ys = [-half + g, half - g]
            return (
                [("bellows", -half), ("bellows", -half + g - 0.03)]
                + [("body", y) for y in body_ys]
                + [("bellows", half - g + 0.03), ("bellows", half)]
            )
        else:  # LOD2
            return [
                ("bellows", -half),
                ("body", -half + g),
                ("body", half - g),
                ("bellows", half),
            ]


def reduce_contour_indices(lod_level: int) -> List[int]:
    """Return bilaterally symmetric subset of indices for LOD simplification while preserving outer silhouette."""
    if lod_level == 0:
        return list(range(36))
    if lod_level == 1:
        # 20-point symmetric profile: preserves X=+-1.64, Z=0.08/4.00, nose chin 6/30, and UV seams 5,14,22,31
        return [0, 2, 4, 5, 6, 8, 11, 13, 14, 16, 18, 20, 22, 23, 25, 28, 30, 31, 32, 34]
    # LOD2: 12-point symmetric profile (divisible by 4 for front nose cap, preserves outer bounds & UV seams)
    return [0, 4, 5, 8, 13, 14, 18, 22, 23, 28, 31, 32]


def compute_quad_uvs(
    p00: Tuple[float, float, float, float, str],
    p10: Tuple[float, float, float, float, str],
    p11: Tuple[float, float, float, float, str],
    p01: Tuple[float, float, float, float, str],
    kind0: str,
    kind1: str,
    t_nose0: float,
    t_nose1: float,
    idx0: int,
    idx1: int,
    car_len: float,
    is_end_car: bool,
) -> List[Tuple[float, float]]:
    """Compute (u, v) for the 4 corners (00, 10, 11, 01) of a loft quad.
    Each point p is (x, y, z, local_st, region_tag).
    """
    half_len = car_len * 0.5

    # Case 0a: Accordion gangway bellows collar -> upper half of gangway_underside (pleated EPDM ribs)
    if kind0 == "bellows" and kind1 == "bellows":
        rect = specs.UV_ATLAS["gangway_underside"]

        def bellows_u(y_val: float) -> float:
            if y_val < 0.0:
                frac = max(0.0, min(1.0, (y_val - (-half_len)) / max(1e-4, specs.GANGWAY_DEPTH)))
            else:
                frac = max(0.0, min(1.0, (half_len - y_val) / max(1e-4, specs.GANGWAY_DEPTH)))
            return 0.05 + 0.90 * frac

        return [
            rect.map_uv(bellows_u(p[1]), 0.60 + 0.32 * p[3])
            for p in (p00, p10, p11, p01)
        ]

    # Case 0b: Recessed end bulkhead step between carbody bevel and bellows -> solid dark charcoal
    if kind0 == "bellows" or kind1 == "bellows":
        rect = specs.UV_ATLAS["gangway_underside"]
        return [
            rect.map_uv(0.25, 0.15),
            rect.map_uv(0.75, 0.15),
            rect.map_uv(0.75, 0.35),
            rect.map_uv(0.25, 0.35),
        ]

    # Case 1a: Lower front bumper chin & wrap-around corners (u >= NOSE_UV_BUMPER_U, indices 5..31)
    if (
        is_end_car
        and kind0 == "nose"
        and kind1 == "nose"
        and t_nose0 >= specs.NOSE_UV_BUMPER_U - 1e-4
        and t_nose1 >= specs.NOSE_UV_BUMPER_U - 1e-4
        and (5 <= idx0 <= 31)
        and (5 <= idx1 <= 31)
    ):
        rect = specs.UV_ATLAS["front_nose"]
        return [
            rect.map_uv(*specs.project_front_nose_st(p[0], p[2]))
            for p in (p00, p10, p11, p01)
        ]

    # Case 1b: EndCar parabolic curved front visor (u >= NOSE_UV_VISOR_U, roof indices 14..22)
    if (
        is_end_car
        and kind0 == "nose"
        and kind1 == "nose"
        and t_nose0 >= specs.NOSE_UV_VISOR_U - 1e-4
        and t_nose1 >= specs.NOSE_UV_VISOR_U - 1e-4
        and (14 <= idx0 <= 22)
        and (14 <= idx1 <= 22)
    ):
        rect = specs.UV_ATLAS["front_nose"]
        return [
            rect.map_uv(*specs.project_front_nose_st(p[0], p[2]))
            for p in (p00, p10, p11, p01)
        ]

    # Case 2: Roof quads (indices 14..22)
    if (14 <= idx0 <= 22) and (14 <= idx1 <= 22):
        rect = specs.UV_ATLAS["roof"]

        def roof_uv(pt, idx_val):
            s_raw = (pt[1] + half_len) / car_len
            # EndCar maps full [0..1] roof; MidCar shares clean center-peach roof strip [0.38..0.96] past mint SMT panel
            s = s_raw if is_end_car else (0.38 + s_raw * 0.58)
            rt = pt[3] if pt[4] == "roof" else (1.0 if idx_val <= 14 else 0.0)
            return rect.map_uv(s, rt)

        return [
            roof_uv(p00, idx0),
            roof_uv(p10, idx1),
            roof_uv(p11, idx1),
            roof_uv(p01, idx0),
        ]

    # Case 3 & 4: Right side (+X, indices 5..14) and Left side (-X, indices 22..31) share mirrored side UV rect
    if ((5 <= idx0 <= 14) and (5 <= idx1 <= 14)) or ((22 <= idx0 <= 31) and (22 <= idx1 <= 31)):
        rect = specs.UV_ATLAS["end_side" if is_end_car else "mid_side"]
        return [
            rect.map_uv((p[1] + half_len) / car_len, p[3])
            for p in (p00, p10, p11, p01)
        ]

    # Case 5: Underside & bottom skirt lip -> solid matte dark slate in lower half of gangway_underside
    rect = specs.UV_ATLAS["gangway_underside"]
    return [
        rect.map_uv(0.25, 0.15),
        rect.map_uv(0.75, 0.15),
        rect.map_uv(0.75, 0.35),
        rect.map_uv(0.25, 0.35),
    ]


def add_shark_fin_antenna(bm: bmesh.types.BMesh, uv_layer, lod_level: int) -> None:
    """Add streamlined white shark-fin radio antenna above front passenger door (Y in [-8.75, -7.50])."""
    if lod_level >= 2:
        return
    # Base sits embedded slightly into roof crown (Z ~ 3.92) and peaks at Z = 4.24 (< 4.30m subway tunnel clearance)
    hw = 0.032  # 6.4 cm thick
    z_base = 3.92
    z_peak = 4.24
    # Trapezoidal profile matching side-view station photo right above front sliding door
    pts_left = [
        Vector((-hw, -8.72, z_base)),
        Vector((-0.016, -8.28, z_peak)),
        Vector((-0.016, -7.92, z_peak)),
        Vector((-hw, -7.52, z_base)),
    ]
    pts_right = [
        Vector((hw, -8.72, z_base)),
        Vector((0.016, -8.28, z_peak)),
        Vector((0.016, -7.92, z_peak)),
        Vector((hw, -7.52, z_base)),
    ]
    vl = [bm.verts.new(p) for p in pts_left]
    vr = [bm.verts.new(p) for p in pts_right]

    faces = [
        bm.faces.new((vl[0], vl[1], vl[2], vl[3])),       # left side
        bm.faces.new((vr[3], vr[2], vr[1], vr[0])),       # right side
        bm.faces.new((vl[0], vr[0], vr[1], vl[1])),       # front swept spine
        bm.faces.new((vl[1], vr[1], vr[2], vl[2])),       # top spine
        bm.faces.new((vl[2], vr[2], vr[3], vl[3])),       # rear edge
    ]
    # Map antenna cleanly onto pure-white area of roof UV
    uv_white = specs.UV_ATLAS["roof"].map_uv(0.15, 0.25)
    for f in faces:
        f.smooth = True
        for loop in f.loops:
            loop[uv_layer].uv = uv_white
        for e in f.edges:
            e.smooth = False


def add_windshield_details(bm: bmesh.types.BMesh, uv_layer, lod_level: int) -> None:
    """Add subtle low-parked 3D wiper blades hugging the curved split windshield panes on EndCar."""
    if lod_level >= 1:
        return
    uv_dark = specs.UV_ATLAS["gangway_underside"].map_uv(0.5, 0.25)

    for side in (-1.0, 1.0):
        x0, z0 = side * 0.82, 1.74
        x1, z1 = side * 0.38, 1.94
        y0 = specs.nose_surface_y_approx(x0, z0) - 0.015
        y1 = specs.nose_surface_y_approx(x1, z1) - 0.015
        t = 0.014
        v = [
            bm.verts.new(Vector((x0, y0, z0))),
            bm.verts.new(Vector((x0 + side * t, y0, z0 + t))),
            bm.verts.new(Vector((x1 + side * t, y1, z1 + t))),
            bm.verts.new(Vector((x1, y1, z1))),
            bm.verts.new(Vector((x0, y0 - t, z0 - t))),
            bm.verts.new(Vector((x0 + side * t, y0 - t, z0))),
            bm.verts.new(Vector((x1 + side * t, y1 - t, z1))),
            bm.verts.new(Vector((x1, y1 - t, z1 - t))),
        ]
        wiper_faces = [
            bm.faces.new((v[0], v[1], v[2], v[3])),
            bm.faces.new((v[4], v[7], v[6], v[5])),
            bm.faces.new((v[0], v[4], v[5], v[1])),
            bm.faces.new((v[1], v[5], v[6], v[2])),
            bm.faces.new((v[2], v[6], v[7], v[3])),
            bm.faces.new((v[3], v[7], v[4], v[0])),
        ]
        for f in wiper_faces:
            f.smooth = False
            for loop in f.loops:
                loop[uv_layer].uv = uv_dark


def build_front_chisel_cap(
    bm: bmesh.types.BMesh,
    uv_layer,
    perim_verts: List[bmesh.types.BMVert],
    perim_data: List[Tuple[float, float, float, float, str]],
    lod_level: int,
) -> None:
    """Close the wide horizontal bullnose chin ring (u = 1.0) with a rounded ridge & vertical bridge quads."""
    rect = specs.UV_ATLAS["front_nose"]
    n_pts = len(perim_verts)
    outer_coords = [(pt[0], pt[2]) for pt in perim_data]

    # Extrude rounded bullnose lip ridge reaching exact -13.598 at x = 0
    lip_verts: List[bmesh.types.BMVert] = []
    lip_coords: List[Tuple[float, float]] = []
    for px, _py, pz, _, _ in perim_data:
        lx = px * 0.99
        lz = pz + (0.66 - pz) * 0.60
        ly = specs.nose_bullnose_y(lx)
        lip_verts.append(bm.verts.new(Vector((lx, ly, lz))))
        lip_coords.append((lx, lz))

    for k in range(n_pts):
        k_next = (k + 1) % n_pts
        try:
            f = bm.faces.new((perim_verts[k_next], perim_verts[k], lip_verts[k], lip_verts[k_next]))
        except ValueError:
            continue
        f.smooth = True
        uvs = [
            rect.map_uv(*specs.project_front_nose_st(*outer_coords[k_next])),
            rect.map_uv(*specs.project_front_nose_st(*outer_coords[k])),
            rect.map_uv(*specs.project_front_nose_st(*lip_coords[k])),
            rect.map_uv(*specs.project_front_nose_st(*lip_coords[k_next])),
        ]
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv

    # Close rounded bullnose lip horizontally using clean vertical top-to-bottom bridge quads/tris
    half_n = n_pts // 2
    q = half_n // 2
    for j in range(q):
        # Right half (+X)
        r_b0, r_b1 = j, j + 1
        r_t0, r_t1 = half_n - j, half_n - j - 1
        if r_b1 == r_t1:
            verts_r = (lip_verts[r_b0], lip_verts[r_b1], lip_verts[r_t0])
            coords_r = (lip_coords[r_b0], lip_coords[r_b1], lip_coords[r_t0])
        else:
            verts_r = (lip_verts[r_b0], lip_verts[r_b1], lip_verts[r_t1], lip_verts[r_t0])
            coords_r = (lip_coords[r_b0], lip_coords[r_b1], lip_coords[r_t1], lip_coords[r_t0])
        try:
            f_r = bm.faces.new(verts_r)
            f_r.smooth = True
            for loop, c_pt in zip(f_r.loops, coords_r):
                loop[uv_layer].uv = rect.map_uv(*specs.project_front_nose_st(*c_pt))
        except ValueError:
            pass

        # Left half (-X)
        l_b0 = (n_pts - j) % n_pts
        l_b1 = n_pts - j - 1
        l_t0 = half_n + j
        l_t1 = half_n + j + 1
        if l_b1 == l_t1:
            verts_l = (lip_verts[l_b1], lip_verts[l_b0], lip_verts[l_t0])
            coords_l = (lip_coords[l_b1], lip_coords[l_b0], lip_coords[l_t0])
        else:
            verts_l = (lip_verts[l_b1], lip_verts[l_b0], lip_verts[l_t0], lip_verts[l_t1])
            coords_l = (lip_coords[l_b1], lip_coords[l_b0], lip_coords[l_t0], lip_coords[l_t1])
        try:
            f_l = bm.faces.new(verts_l)
            f_l.smooth = True
            for loop, c_pt in zip(f_l.loops, coords_l):
                loop[uv_layer].uv = rect.map_uv(*specs.project_front_nose_st(*c_pt))
        except ValueError:
            pass


def build_car_mesh_object(name: str, is_end_car: bool, lod_level: int, mat: bpy.types.Material) -> bpy.types.Object:
    car_len = specs.END_CAR_LENGTH if is_end_car else specs.MID_CAR_LENGTH
    stations = get_stations(is_end_car, lod_level)
    keep_idx = reduce_contour_indices(lod_level)
    n_pts = len(keep_idx)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # Build rings
    rings_data: List[List[Tuple[float, float, float, float, str]]] = []
    rings_verts: List[List[bmesh.types.BMVert]] = []
    rings_kind: List[str] = []
    rings_t_nose: List[float] = []

    for kind, val in stations:
        if kind == "nose":
            full_contour = specs.build_chisel_station_contour(val, inset_window_band=False)
            t_nose_val = val
        elif kind == "bevel":
            full_contour = specs.build_body_bevel_contour(val)
            t_nose_val = -1.0
        elif kind == "bellows":
            full_contour = specs.build_gangway_bellows_contour(val)
            t_nose_val = -1.0
        else:
            full_contour = specs.build_station_contour(val, is_end_car=is_end_car, inset_window_band=False)
            t_nose_val = -1.0

        sub_contour = [full_contour[i] for i in keep_idx]
        rings_data.append(sub_contour)
        rings_kind.append(kind)
        rings_t_nose.append(t_nose_val)
        verts = [bm.verts.new(Vector((pt[0], pt[1], pt[2]))) for pt in sub_contour]
        rings_verts.append(verts)

    # Loft quads between consecutive rings
    for s_idx in range(len(stations) - 1):
        k0 = rings_kind[s_idx]
        k1 = rings_kind[s_idx + 1]
        t0 = rings_t_nose[s_idx]
        t1 = rings_t_nose[s_idx + 1]
        d0 = rings_data[s_idx]
        d1 = rings_data[s_idx + 1]
        v0 = rings_verts[s_idx]
        v1 = rings_verts[s_idx + 1]

        for k in range(n_pts):
            k_next = (k + 1) % n_pts
            idx0 = keep_idx[k]
            idx1 = keep_idx[k_next]

            # Guard against degenerate zero-area faces
            verts_quad = [v0[k], v0[k_next], v1[k_next], v1[k]]
            if len({v for v in verts_quad}) < 3:
                continue
            try:
                f = bm.faces.new((v0[k], v0[k_next], v1[k_next], v1[k]))
            except ValueError:
                continue

            f.smooth = True
            uvs = compute_quad_uvs(
                d0[k], d0[k_next], d1[k_next], d1[k],
                k0, k1, t0, t1, idx0, idx1, car_len, is_end_car,
            )
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv

    # End caps (front and rear)
    # Front cap (stations[0])
    if is_end_car:
        build_front_chisel_cap(bm, uv_layer, rings_verts[0], rings_data[0], lod_level)
    else:
        front_verts = rings_verts[0]
        try:
            f_front = bm.faces.new(list(reversed(front_verts)))
            f_front.smooth = False
            rect = specs.UV_ATLAS["gangway_underside"]
            for loop in f_front.loops:
                loop[uv_layer].uv = rect.map_uv(0.5, 0.25)
            for e in f_front.edges:
                e.smooth = False
        except ValueError:
            pass

    # Rear cap (stations[-1])
    rear_verts = rings_verts[-1]
    try:
        f_rear = bm.faces.new(rear_verts)
        f_rear.smooth = False
        rect = specs.UV_ATLAS["gangway_underside"]
        for loop in f_rear.loops:
            loop[uv_layer].uv = rect.map_uv(0.5, 0.25)
        for e in f_rear.edges:
            e.smooth = False
    except ValueError:
        pass

    # Triangulate n-gon end caps cleanly
    ngon_faces = [f for f in bm.faces if len(f.verts) > 4]
    if ngon_faces:
        bmesh.ops.triangulate(bm, faces=ngon_faces)

    # Extra 3D details on EndCar
    if is_end_car:
        add_shark_fin_antenna(bm, uv_layer, lod_level)
        add_windshield_details(bm, uv_layer, lod_level)

    # Weld any coincident verts, fix all face normals outward, and remove degenerate zero-area faces
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    zero_faces = [f for f in bm.faces if f.calc_area() < 1e-6]
    if zero_faces:
        bmesh.ops.delete(bm, geom=zero_faces, context="FACES")

    # Keep sculpted superellipsoidal nose smooth above bumper apron; crisp creases on pocket & bellows step
    bm.edges.ensure_lookup_table()
    for e in bm.edges:
        if len(e.link_faces) == 2:
            n0 = e.link_faces[0].normal
            n1 = e.link_faces[1].normal
            if n0.length > 0 and n1.length > 0:
                ang = n0.angle(n1, 0.0)
                mid = (e.verts[0].co + e.verts[1].co) * 0.5
                thresh = math.radians(75.0) if (is_end_car and mid.y < -8.70 and mid.z > 0.65) else math.radians(45.0)
                if ang > thresh:
                    e.smooth = False

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    # Clamp all UVs strictly into [0.001, 0.999] to guarantee zero LOD atlas bleed
    if mesh.uv_layers.active:
        for uv_loop in mesh.uv_layers.active.data:
            uv_loop.uv.x = max(0.001, min(0.999, uv_loop.uv.x))
            uv_loop.uv.y = max(0.001, min(0.999, uv_loop.uv.y))

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)

    # Apply sharp edge splitting directly so exported FBX geometry name stays exact (no .001)
    mod = obj.modifiers.new(name="SharpSplit", type="EDGE_SPLIT")
    mod.use_edge_angle = False
    mod.use_edge_sharp = True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier="SharpSplit")

    obj.name = name
    obj.data.name = name
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    return obj


def export_single_fbx(obj: bpy.types.Object, filepath: str) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Scale mesh data x100 temporarily and export with global_scale=0.01 so
    # raw FBX vertices are in centimeters with UnitScaleFactor=1.0 (CS2 standard).
    obj.data.transform(Matrix.Scale(100.0, 4))
    try:
        bpy.ops.export_scene.fbx(
            filepath=filepath,
            use_selection=True,
            global_scale=0.01,
            apply_unit_scale=True,
            apply_scale_options="FBX_SCALE_ALL",
            bake_space_transform=True,
            axis_forward="-Z",
            axis_up="Y",
            object_types={"MESH"},
            use_mesh_modifiers=True,
            mesh_smooth_type="FACE",
            use_tspace=True,
            add_leaf_bones=False,
            path_mode="AUTO",
        )
    finally:
        obj.data.transform(Matrix.Scale(0.01, 4))


def build_5car_preview_blend() -> None:
    """Create a 5-car trainset arrangement blend file sharing ONE studio PBR material."""
    clear_scene()
    end_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTEndCar")
    shared_mat = create_cs2_preview_material("SMT_Shared_Mtl", end_dir, "SMTEndCar")

    # 5-car formation total length = 2*27.196 + 3*24.768 = 128.696 m
    # Car centers along Y (front nose points toward -Y):
    # Car 1 (Lead EndCar): nose at -64.348, rear at -37.152 -> center Y = -50.750
    # Car 2 (MidCar): -37.152 to -12.384 -> center Y = -24.768
    # Car 3 (MidCar): -12.384 to +12.384 -> center Y = 0.000
    # Car 4 (MidCar): +12.384 to +37.152 -> center Y = +24.768
    # Car 5 (Rear EndCar, rotated 180 deg around Z): +37.152 to +64.348 -> center Y = +50.750
    car1 = build_car_mesh_object("SMT_Car1_Lead", True, 0, shared_mat)
    car1.location = (0.0, -50.750, 0.0)

    for idx, y_pos in enumerate((-24.768, 0.0, 24.768), start=2):
        mc = build_car_mesh_object(f"SMT_Car{idx}_Mid", False, 0, shared_mat)
        mc.location = (0.0, y_pos, 0.0)

    car5 = build_car_mesh_object("SMT_Car5_Rear", True, 0, shared_mat)
    car5.location = (0.0, 50.750, 0.0)
    car5.rotation_euler = (0.0, 0.0, math.pi)

    # Neutral studio ground / subtle reference guideway slab (y in [-80, 80])
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "Preview_Ground"
    ground.scale = (260.0, 260.0, 1.0)
    g_mat = bpy.data.materials.new("Ground_Mat")
    g_mat.use_nodes = True
    bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.14, 0.15, 0.17, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.78
    ground.data.materials.append(g_mat)

    # Add subtle T-shaped guideway reference beam underneath (fits inside narrower 2.46m subway-gauge pocket)
    bm_rail = bmesh.new()
    y_r0, y_r1 = -75.0, 75.0
    profile_rail = [
        (-0.90, 0.00), (0.90, 0.00),
        (0.90, 0.34), (1.14, 0.39), (1.14, 0.52),
        (-1.14, 0.52), (-1.14, 0.39), (-0.90, 0.34),
    ]
    v_front = [bm_rail.verts.new(Vector((px, y_r0, pz))) for px, pz in profile_rail]
    v_back = [bm_rail.verts.new(Vector((px, y_r1, pz))) for px, pz in profile_rail]
    for i in range(len(profile_rail)):
        j = (i + 1) % len(profile_rail)
        bm_rail.faces.new((v_front[i], v_front[j], v_back[j], v_back[i]))
    bm_rail.faces.new(list(reversed(v_front)))
    bm_rail.faces.new(v_back)
    bmesh.ops.recalc_face_normals(bm_rail, faces=bm_rail.faces)
    rail_mesh = bpy.data.meshes.new("Preview_Guideway")
    bm_rail.to_mesh(rail_mesh)
    bm_rail.free()
    rail_obj = bpy.data.objects.new("Preview_Guideway", rail_mesh)
    bpy.context.collection.objects.link(rail_obj)
    r_mat = bpy.data.materials.new("Guideway_Concrete")
    r_mat.use_nodes = True
    r_bsdf = r_mat.node_tree.nodes.get("Principled BSDF")
    if r_bsdf:
        r_bsdf.inputs["Base Color"].default_value = (0.48, 0.50, 0.52, 1.0)
        r_bsdf.inputs["Roughness"].default_value = 0.85
    rail_obj.data.materials.append(r_mat)

    blend_path = os.path.join(specs.PROJECT_ROOT, "blend", "SMT_5Car_Preview.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved 5-car preview scene -> {blend_path}")


def write_settings_json(asset_dir: str, prefix: str, source_rel_prefix: Optional[str] = None) -> None:
    """
    Write official CS2 settings.json for texture sharing:
      - source_rel_prefix is None: SMTEndCar LOD1/LOD2 share SMTEndCar_*.png
      - source_rel_prefix is '../SMTEndCar/SMTEndCar': SMTMidCar Main/LOD1/LOD2 share SMTEndCar_*.png
    """
    maps = ["BaseColor", "ControlMask", "Emissive", "MaskMap", "Normal"]
    shared = {}
    if source_rel_prefix is None:
        for lod_tag in ("LOD1", "LOD2"):
            for m in maps:
                shared[f"{prefix}_{lod_tag}_{m}.png"] = f"{prefix}_{m}.png"
    else:
        for lod_tag in ("", "_LOD1", "_LOD2"):
            for m in maps:
                shared[f"{prefix}{lod_tag}_{m}.png"] = f"{source_rel_prefix}_{m}.png"
    settings_path = os.path.join(asset_dir, "settings.json")
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump({"sharedAssets": shared}, f, indent=2)
    print(f"Wrote {settings_path} ({len(shared)} sharedAssets)")


def main() -> None:
    clear_scene()
    end_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTEndCar")
    mid_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTMidCar")
    for legacy in ("SMT_EndCar", "SMT_MidCar"):
        legacy_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", legacy)
        if os.path.isdir(legacy_dir):
            shutil.rmtree(legacy_dir)
    lods_root = os.path.join(specs.PROJECT_ROOT, "import_ready_lods")
    if os.path.isdir(lods_root):
        shutil.rmtree(lods_root)

    # Build and export complete official-spec package (Main + LOD1 + LOD2 + shared settings.json)
    # directly inside import_ready/SMTEndCar/ and import_ready/SMTMidCar/ (no underscores in asset name).
    configs = [
        ("SMTEndCar", True, 0, os.path.join(end_dir, "SMTEndCar.fbx")),
        ("SMTEndCar_LOD1", True, 1, os.path.join(end_dir, "SMTEndCar_LOD1.fbx")),
        ("SMTEndCar_LOD2", True, 2, os.path.join(end_dir, "SMTEndCar_LOD2.fbx")),
        ("SMTMidCar", False, 0, os.path.join(mid_dir, "SMTMidCar.fbx")),
        ("SMTMidCar_LOD1", False, 1, os.path.join(mid_dir, "SMTMidCar_LOD1.fbx")),
        ("SMTMidCar_LOD2", False, 2, os.path.join(mid_dir, "SMTMidCar_LOD2.fbx")),
    ]

    for idx, (obj_name, is_end, lod, fbx_path) in enumerate(configs):
        mat = create_clean_export_material(obj_name)
        obj = build_car_mesh_object(obj_name, is_end, lod, mat)
        export_single_fbx(obj, fbx_path)
        # Offset in SMT_Assets.blend for clean inspection
        obj.location = (idx * 6.0, 0.0, 0.0)
        print(f"Built & exported {obj_name} -> {fbx_path}")

    write_settings_json(end_dir, "SMTEndCar", source_rel_prefix=None)
    write_settings_json(mid_dir, "SMTMidCar", source_rel_prefix="../SMTEndCar/SMTEndCar")

    assets_blend = os.path.join(specs.PROJECT_ROOT, "blend", "SMT_Assets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=assets_blend)
    print(f"Saved assets blend -> {assets_blend}")

    build_5car_preview_blend()


if __name__ == "__main__":
    main()
