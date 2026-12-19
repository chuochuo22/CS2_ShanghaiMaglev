"""Automated CS2 compliance & mathematical train-corridor clearance verification
for Phase 2 Step 2.2 Buildings (SMTStation & SMTDepot).
Run with: blender.exe -b -P scripts/verify_building_assets.py
"""

from __future__ import annotations

import json
import os
import sys
from typing import Dict, List, Sequence, Tuple

import bpy
from io_scene_fbx import parse_fbx

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_building_specs as bspecs
from smt_specs import PROJECT_ROOT
from verify_assets import read_png_info_and_blue_max


def _fbx_children(node, tag: bytes):
    return [c for c in node.elems if c.id == tag]


def _inspect_fbx_raw(fbx_path: str) -> Tuple[float, Tuple[float, float, float], int]:
    root, _ = parse_fbx.parse(fbx_path)
    unit_scale = None
    for gs in _fbx_children(root, b"GlobalSettings"):
        for p70 in _fbx_children(gs, b"Properties70"):
            for p in _fbx_children(p70, b"P"):
                if p.props and p.props[0] == b"UnitScaleFactor":
                    unit_scale = float(p.props[4])
    lcl_scale = (1.0, 1.0, 1.0)
    for objs in _fbx_children(root, b"Objects"):
        for mdl in _fbx_children(objs, b"Model"):
            for p70 in _fbx_children(mdl, b"Properties70"):
                for p in _fbx_children(p70, b"P"):
                    if p.props and p.props[0] == b"Lcl Scaling":
                        lcl_scale = (float(p.props[4]), float(p.props[5]), float(p.props[6]))
        embedded_textures = len(_fbx_children(objs, b"Texture")) + len(_fbx_children(objs, b"Video"))
    return unit_scale, lcl_scale, embedded_textures


def _tri_aabb_overlaps(v0: Tuple[float, float, float], v1: Tuple[float, float, float], v2: Tuple[float, float, float], box: bspecs.CS2BoxCorridor) -> bool:
    """Fast SAT-free exact triangle-vs-AABB intersection check via midpoint/centroid/edge sampling + AABB overlap."""
    tx0 = min(v0[0], v1[0], v2[0])
    tx1 = max(v0[0], v1[0], v2[0])
    ty0 = min(v0[1], v1[1], v2[1])
    ty1 = max(v0[1], v1[1], v2[1])
    tz0 = min(v0[2], v1[2], v2[2])
    tz1 = max(v0[2], v1[2], v2[2])

    eps = 1e-4
    if (
        tx1 <= box.x_min + eps
        or tx0 >= box.x_max - eps
        or ty1 <= box.y_min + eps
        or ty0 >= box.y_max - eps
        or tz1 <= box.z_min + eps
        or tz0 >= box.z_max - eps
    ):
        return False

    # Sample triangle densely (vertices, edge quarters, centroid, barycentric interior)
    for a in range(5):
        for b in range(5 - a):
            u = a / 4.0
            v = b / 4.0
            w = 1.0 - u - v
            px = u * v0[0] + v * v1[0] + w * v2[0]
            py = u * v0[1] + v * v1[1] + w * v2[1]
            pz = u * v0[2] + v * v1[2] + w * v2[2]
            if box.contains_point(px, py, pz, eps=eps):
                return True

    # Also test box center & 8 corners vs edge-line segments intersecting box via Liang-Barsky
    def seg_hits_box(p: Tuple[float, float, float], q: Tuple[float, float, float]) -> bool:
        t0, t1 = 0.0, 1.0
        bmins = (box.x_min + eps, box.y_min + eps, box.z_min + eps)
        bmaxs = (box.x_max - eps, box.y_max - eps, box.z_max - eps)
        for k in range(3):
            d = q[k] - p[k]
            if abs(d) < 1e-9:
                if p[k] <= bmins[k] or p[k] >= bmaxs[k]:
                    return False
            else:
                inv = 1.0 / d
                tn = (bmins[k] - p[k]) * inv
                tf = (bmaxs[k] - p[k]) * inv
                if tn > tf:
                    tn, tf = tf, tn
                t0 = max(t0, tn)
                t1 = min(t1, tf)
                if t0 >= t1:
                    return False
        return t0 < t1

    if seg_hits_box(v0, v1) or seg_hits_box(v1, v2) or seg_hits_box(v2, v0):
        return True

    # Finally check whether box interior line segments pierce the triangle plane (handles large spanning faces!)
    e1 = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
    e2 = (v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2])
    nx = e1[1] * e2[2] - e1[2] * e2[1]
    ny = e1[2] * e2[0] - e1[0] * e2[2]
    nz = e1[0] * e2[1] - e1[1] * e2[0]
    n_len2 = nx * nx + ny * ny + nz * nz
    if n_len2 < 1e-12:
        return False

    # Check the 4 space diagonals of the AABB against the triangle via Moller-Trumbore
    bx0, bx1 = box.x_min + eps, box.x_max - eps
    by0, by1 = box.y_min + eps, box.y_max - eps
    bz0, bz1 = box.z_min + eps, box.z_max - eps
    diags = (
        ((bx0, by0, bz0), (bx1, by1, bz1)),
        ((bx1, by0, bz0), (bx0, by1, bz1)),
        ((bx0, by1, bz0), (bx1, by0, bz1)),
        ((bx0, by0, bz1), (bx1, by1, bz0)),
    )
    for orig, end in diags:
        dx, dy, dz = end[0] - orig[0], end[1] - orig[1], end[2] - orig[2]
        px = dy * e2[2] - dz * e2[1]
        py = dz * e2[0] - dx * e2[2]
        pz = dx * e2[1] - dy * e2[0]
        det = e1[0] * px + e1[1] * py + e1[2] * pz
        if abs(det) < 1e-10:
            continue
        inv_det = 1.0 / det
        tx, ty, tz = orig[0] - v0[0], orig[1] - v0[1], orig[2] - v0[2]
        u = (tx * px + ty * py + tz * pz) * inv_det
        if u < 0.0 or u > 1.0:
            continue
        qx = ty * e1[2] - tz * e1[1]
        qy = tz * e1[0] - tx * e1[2]
        qz = tx * e1[1] - ty * e1[0]
        v = (dx * qx + dy * qy + dz * qz) * inv_det
        if v < 0.0 or (u + v) > 1.0:
            continue
        t = (e2[0] * qx + e2[1] * qy + e2[2] * qz) * inv_det
        if 0.0 <= t <= 1.0:
            return True

    return False


def _verify_building_group(
    asset_name: str,
    corridors: Sequence[bspecs.CS2BoxCorridor],
    expected_cs2_x: Tuple[float, float],
    expected_cs2_y: Tuple[float, float],
    expected_cs2_z: Tuple[float, float],
) -> None:
    asset_dir = os.path.join(bspecs.BUILDING_EXPORT_ROOT, asset_name)
    assert os.path.isdir(asset_dir), f"Missing asset directory: {asset_dir}"
    print(f"\n=== Verifying {asset_name} ({asset_dir}) ===")

    # 1. Check 5 2048x2048 PNGs & MaskMap.B == 0
    suffixes = ("BaseColor", "ControlMask", "Emissive", "MaskMap", "Normal")
    for suf in suffixes:
        png_path = os.path.join(asset_dir, f"{asset_name}_{suf}.png")
        assert os.path.isfile(png_path), f"Missing texture: {png_path}"
        w, h, bit_depth, color_type, max_b = read_png_info_and_blue_max(
            png_path, check_blue_zero=(suf == "MaskMap")
        )
        assert (w, h) == (2048, 2048), f"{png_path}: expected 2048x2048, got {(w, h)}"
        assert color_type == 6 and bit_depth == 8, f"{png_path}: expected 8-bit RGBA, got type={color_type}, depth={bit_depth}"
        if suf == "MaskMap":
            assert max_b == 0, f"{png_path}: MaskMap.B must strictly be 0, got max_B={max_b}"
        print(f"  [OK] {os.path.basename(png_path)}: {w}x{h} RGBA8" + (f" (max_B={max_b})" if suf == "MaskMap" else ""))

    # 2. Check settings.json (10 sharedAssets for LOD1 & LOD2)
    settings_path = os.path.join(asset_dir, "settings.json")
    assert os.path.isfile(settings_path), f"Missing {settings_path}"
    with open(settings_path, "r", encoding="utf-8") as f:
        sdata = json.load(f)
    assert sdata.get("importMode") == "Default"
    assert sdata.get("materialTemplate") == "Default"
    shared = sdata.get("sharedAssets", [])
    assert len(shared) == 10, f"Expected 10 sharedAssets, got {len(shared)}"
    expected_pairs = {(f"{asset_name}_{suf}.png", lod) for lod in ("LOD1", "LOD2") for suf in suffixes}
    actual_pairs = {(e["fileName"], e["lod"]) for e in shared}
    assert actual_pairs == expected_pairs, f"sharedAssets mismatch: {actual_pairs ^ expected_pairs}"
    print("  [OK] settings.json: Default/Default + 10 sharedAssets verified")

    # 3. Inspect Main, LOD1, LOD2 FBX files
    tri_counts: Dict[str, int] = {}
    for lod_tag in ("", "_LOD1", "_LOD2"):
        expected_name = f"{asset_name}{lod_tag}"
        fbx_path = os.path.join(asset_dir, f"{expected_name}.fbx")
        assert os.path.isfile(fbx_path), f"Missing FBX: {fbx_path}"

        unit_scale, lcl_scale, embedded = _inspect_fbx_raw(fbx_path)
        assert abs(unit_scale - 1.0) < 1e-4, f"{fbx_path}: UnitScaleFactor={unit_scale} != 1.0"
        assert all(abs(s - 1.0) < 1e-4 for s in lcl_scale), f"{fbx_path}: Lcl Scaling={lcl_scale} != (1,1,1)"
        assert embedded == 0, f"{fbx_path}: found {embedded} embedded textures/videos"

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=fbx_path)
        objs = [o for o in bpy.data.objects if o.type == "MESH"]
        assert len(objs) == 1, f"{fbx_path}: expected 1 mesh object, got {len(objs)}"
        obj = objs[0]
        assert obj.name == expected_name, f"Object name '{obj.name}' != '{expected_name}'"
        assert obj.data.name == expected_name, f"Mesh name '{obj.data.name}' != '{expected_name}'"
        assert len(obj.data.materials) == 1 and obj.data.materials[0].name == expected_name, (
            f"Material mismatch in {fbx_path}: {[m.name for m in obj.data.materials]}"
        )
        assert len(obj.data.color_attributes) == 0, f"{fbx_path}: found forbidden vertex colors!"
        assert len(obj.data.uv_layers) == 1, f"{fbx_path}: expected 1 UV layer, got {len(obj.data.uv_layers)}"

        mesh = obj.data
        uv_layer = mesh.uv_layers[0].data
        for l_idx in range(len(uv_layer)):
            u, v = uv_layer[l_idx].uv
            assert 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0, f"{fbx_path}: UV out of [0,1]: {(u, v)}"

        mesh.calc_loop_triangles()
        tris = len(mesh.loop_triangles)
        tri_counts[expected_name] = tris

        # Degenerate check + CS2 coordinate bounding box + exact Train-Corridor Clearance check
        cs2_verts = [bspecs.blender_to_cs2(*(obj.matrix_world @ v.co)) for v in mesh.vertices]
        xs = [p[0] for p in cs2_verts]
        ys = [p[1] for p in cs2_verts]
        zs = [p[2] for p in cs2_verts]
        bx = (min(xs), max(xs))
        by = (min(ys), max(ys))
        bz = (min(zs), max(zs))

        if lod_tag == "":
            assert abs(bx[0] - expected_cs2_x[0]) < 1.5 and abs(bx[1] - expected_cs2_x[1]) < 1.5, f"CS2 X bounds {bx} != {expected_cs2_x}"
            assert abs(by[0] - expected_cs2_y[0]) < 1.0 and abs(by[1] - expected_cs2_y[1]) < 1.0, f"CS2 Y bounds {by} != {expected_cs2_y}"
            assert abs(bz[0] - expected_cs2_z[0]) < 1.5 and abs(bz[1] - expected_cs2_z[1]) < 1.5, f"CS2 Z bounds {bz} != {expected_cs2_z}"

        for poly in mesh.polygons:
            assert poly.area > 1e-8, f"{fbx_path}: degenerate face area={poly.area}"

        for lt in mesh.loop_triangles:
            v0 = cs2_verts[lt.vertices[0]]
            v1 = cs2_verts[lt.vertices[1]]
            v2 = cs2_verts[lt.vertices[2]]
            for cor in corridors:
                if _tri_aabb_overlaps(v0, v1, v2, cor):
                    raise AssertionError(
                        f"CLEARANCE VIOLATION in {expected_name}! Triangle {v0}, {v1}, {v2} "
                        f"intersects corridor '{cor.name}' X[{cor.x_min},{cor.x_max}] "
                        f"Y[{cor.y_min},{cor.y_max}] Z[{cor.z_min},{cor.z_max}]"
                    )

        print(
            f"  [OK] {expected_name}.fbx: {tris} tris | CS2 Bounds X={bx[0]:+.2f}..{bx[1]:+.2f}, "
            f"Y={by[0]:+.2f}..{by[1]:+.2f}, Z={bz[0]:+.2f}..{bz[1]:+.2f} | 0 corridor hits"
        )

    t_main = tri_counts[asset_name]
    t_lod1 = tri_counts[f"{asset_name}_LOD1"]
    t_lod2 = tri_counts[f"{asset_name}_LOD2"]
    assert t_lod1 < 0.5 * t_main, f"{asset_name}_LOD1 ({t_lod1}) >= 0.5 * Main ({t_main})"
    assert t_lod2 < t_lod1, f"{asset_name}_LOD2 ({t_lod2}) >= LOD1 ({t_lod1})"
    assert t_lod2 < 500, f"{asset_name}_LOD2 ({t_lod2}) >= 500 tris limit"
    print(f"  [OK] LOD hierarchy: Main={t_main} -> LOD1={t_lod1} ({100.0*t_lod1/t_main:.1f}%) -> LOD2={t_lod2} (<500)")


def main() -> None:
    entries = sorted(os.listdir(bspecs.BUILDING_EXPORT_ROOT))
    assert entries == ["SMTDepot", "SMTStation"], f"Unexpected folders in import_ready_buildings: {entries}"

    _verify_building_group(
        bspecs.STATION_ASSET_NAME,
        bspecs.STATION_CLEARANCE_CORRIDORS,
        expected_cs2_x=(-78.6, 78.6),
        expected_cs2_y=(-0.35, 21.5),
        expected_cs2_z=(-22.5, 19.3),
    )
    _verify_building_group(
        bspecs.DEPOT_ASSET_NAME,
        bspecs.DEPOT_CLEARANCE_CORRIDORS,
        expected_cs2_x=(-13.2, 13.2),
        expected_cs2_y=(-0.60, 14.5),
        expected_cs2_z=(-82.6, 66.8),
    )

    # Verify both 256x256 transparent icons
    for icon_name in ("SMT_Station_Icon.png", "SMT_Depot_Icon.png"):
        icon_path = os.path.join(PROJECT_ROOT, "thumbnail", icon_name)
        assert os.path.isfile(icon_path), f"Missing icon: {icon_path}"
        w, h, bd, ct, _ = read_png_info_and_blue_max(icon_path, check_blue_zero=False)
        assert (w, h) == (256, 256) and ct == 6 and bd == 8, f"Invalid icon {icon_path}: {(w, h, bd, ct)}"
        print(f"  [OK] {icon_name}: 256x256 RGBA8")

    print("\nALL PHASE 2.2 BUILDING VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
