"""Automated verification for CS2 Shanghai Maglev Phase 2 Route B Shallow-Plinth Guideway."""

from __future__ import annotations

import json
import math
import os
import re
import sys
from typing import Dict, Optional

import bpy
from io_scene_fbx import parse_fbx

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as train_specs
import smt_track_specs as tspecs
from verify_assets import read_png_info_and_blue_max


def verify_track_textures() -> None:
    print("=== Verifying 1024x1024 8-bit 4-Map Route B Guideway Textures ===")
    suffixes = ["BaseColor", "MaskMap", "Normal", "ControlMask"]
    g_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    for suf in suffixes:
        path = os.path.join(g_dir, f"SMTGuideway_{suf}.png")
        if not os.path.isfile(path):
            raise AssertionError(f"Missing track texture: {path}")
        w, h, bd, ct, max_b = read_png_info_and_blue_max(path, check_blue_zero=(suf == "MaskMap"))
        assert (w, h) == (tspecs.TRACK_TEX_SIZE, tspecs.TRACK_TEX_SIZE), (
            f"{path} size {(w, h)} != ({tspecs.TRACK_TEX_SIZE}, {tspecs.TRACK_TEX_SIZE})"
        )
        assert bd == 8 and ct == 6, f"{path} bit_depth={bd}, color_type={ct}"
        if suf == "MaskMap":
            assert max_b == 0, f"{path} Blue channel must be strictly 0, got max={max_b}"
        print(f"  [PASS] SMTGuideway_{suf}.png ({w}x{h}, 8-bit RGBA{', MaskMap.B=0' if suf == 'MaskMap' else ''})")

    # Verify strict V-axis wrap periodicity on BaseColor (top row vs bottom row max RGB diff <= 8/255)
    base_path = os.path.join(g_dir, "SMTGuideway_BaseColor.png")
    img = bpy.data.images.load(base_path, check_existing=False)
    try:
        w, h = img.size[0], img.size[1]
        px = list(img.pixels[:])
        row0 = px[0 : w * 4]
        row_last = px[(h - 1) * w * 4 : h * w * 4]
        max_diff = max(
            abs(row0[i] - row_last[i]) * 255.0
            for x in range(w)
            for i in range(x * 4, x * 4 + 3)
        )
        assert max_diff <= 8.0, f"{base_path} V-seam diff {max_diff:.2f}/255 > 8.0"
        print(f"  [PASS] SMTGuideway_BaseColor.png V-wrap periodicity max RGB diff = {max_diff:.2f}/255 (<= 8.0)")
    finally:
        bpy.data.images.remove(img)


def verify_track_settings_and_layout() -> None:
    print("\n=== Verifying import_ready_track/ Layout, ParseName, & settings.json ===")
    entries = sorted(os.listdir(tspecs.TRACK_EXPORT_ROOT))
    assert entries == ["SMTConcreteBed", "SMTGuideway"], (
        f"{tspecs.TRACK_EXPORT_ROOT}: expected strictly ['SMTConcreteBed', 'SMTGuideway'], found {entries}"
    )
    print("  [PASS] import_ready_track/ contains strictly ['SMTConcreteBed', 'SMTGuideway']")

    maps = ["BaseColor", "ControlMask", "MaskMap", "Normal"]

    # 1. Verify SMTGuideway (owner of the 4 shared 1K PNGs)
    g_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    g_pat = re.compile(r"^(?:SMTGuideway(?:_LOD[12])?(?:\.fbx|_(?:BaseColor|ControlMask|MaskMap|Normal)\.png)|settings\.json)$")
    for fn in os.listdir(g_dir):
        assert g_pat.match(fn), f"{g_dir}: unexpected or non-ParseName-compliant filename '{fn}'"

    g_settings = os.path.join(g_dir, "settings.json")
    assert os.path.isfile(g_settings), f"Missing settings.json: {g_settings}"
    with open(g_settings, "r", encoding="utf-8") as f:
        g_data = json.load(f)

    assert g_data.get("SurfacePostProcessor", {}).get("materialTemplate") == "Curved", (
        f"{g_settings}: SurfacePostProcessor.materialTemplate != 'Curved'"
    )
    g_shared = g_data.get("sharedAssets", {})
    for lod_tag in ("LOD1", "LOD2"):
        for m in maps:
            key = f"SMTGuideway_{lod_tag}_{m}.png"
            exp_target = f"SMTGuideway_{m}.png"
            assert g_shared.get(key) == exp_target, f"{g_settings}: {key} -> {g_shared.get(key)} != {exp_target}"
            assert os.path.isfile(os.path.join(g_dir, exp_target)), f"Missing {exp_target}"
    print(f"  [PASS] import_ready_track/SMTGuideway/settings.json (materialTemplate='Curved', {len(g_shared)} sharedAssets)")

    # 2. Verify SMTConcreteBed (zero PNGs; 12 cross-folder sharedAssets -> ../SMTGuideway/SMTGuideway_*.png)
    b_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTConcreteBed")
    b_pat = re.compile(r"^(?:SMTConcreteBed(?:_LOD[12])?\.fbx|settings\.json)$")
    for fn in os.listdir(b_dir):
        assert b_pat.match(fn), f"{b_dir}: unexpected file '{fn}' (expected 0 PNGs + 3 FBXs + settings.json)"

    b_settings = os.path.join(b_dir, "settings.json")
    assert os.path.isfile(b_settings), f"Missing settings.json: {b_settings}"
    with open(b_settings, "r", encoding="utf-8") as f:
        b_data = json.load(f)

    assert b_data.get("SurfacePostProcessor", {}).get("materialTemplate") == "Curved", (
        f"{b_settings}: SurfacePostProcessor.materialTemplate != 'Curved'"
    )
    b_shared = b_data.get("sharedAssets", {})
    for prefix_tag in ("SMTConcreteBed", "SMTConcreteBed_LOD1", "SMTConcreteBed_LOD2"):
        for m in maps:
            key = f"{prefix_tag}_{m}.png"
            exp_target = f"../SMTGuideway/SMTGuideway_{m}.png"
            assert b_shared.get(key) == exp_target, f"{b_settings}: {key} -> {b_shared.get(key)} != {exp_target}"
            resolved = os.path.normpath(os.path.join(b_dir, exp_target))
            assert os.path.isfile(resolved), f"Missing shared texture target: {resolved}"
    print(f"  [PASS] import_ready_track/SMTConcreteBed/settings.json (0 PNGs, materialTemplate='Curved', {len(b_shared)} sharedAssets)")


def _verify_raw_fbx_bounds(
    fbx_path: str,
    fname: str,
    exp_name: str,
    exp_x_cm: float,
    exp_y_min_cm: float,
    exp_y_max_cm: float,
    exp_z_cm: float,
    exp_x_min_cm: Optional[float] = None,
    exp_x_max_cm: Optional[float] = None,
) -> None:
    elem, _ = parse_fbx.parse(fbx_path)
    unit_scale = None
    lcl_scaling = None
    verts = None
    geom_names, model_names, mat_names = [], [], []
    tex_count = vid_count = 0

    def decode(b: bytes) -> str:
        return b.split(b"\x00")[0].decode("utf-8", errors="replace")

    def walk(node) -> None:
        nonlocal unit_scale, lcl_scaling, verts, tex_count, vid_count
        if node.id == b"Vertices":
            verts = node.props[0]
        elif node.id == b"Geometry" and len(node.props) >= 2:
            geom_names.append(decode(node.props[1]))
        elif node.id == b"Model" and len(node.props) >= 2:
            model_names.append(decode(node.props[1]))
        elif node.id == b"Material" and len(node.props) >= 2:
            mat_names.append(decode(node.props[1]))
        elif node.id == b"Texture":
            tex_count += 1
        elif node.id == b"Video":
            vid_count += 1
        elif node.id == b"P" and len(node.props) > 0:
            if node.props[0] == b"UnitScaleFactor":
                unit_scale = float(node.props[4])
            elif node.props[0] == b"Lcl Scaling":
                lcl_scaling = [float(x) for x in node.props[4:7]]
        for child in node.elems:
            walk(child)

    walk(elem)
    assert unit_scale is not None and abs(unit_scale - 1.0) < 1e-3, f"{fname}: UnitScaleFactor={unit_scale}"
    assert lcl_scaling is not None and all(abs(s - 1.0) < 1e-3 for s in lcl_scaling), f"{fname}: Lcl Scaling={lcl_scaling}"
    assert tex_count == 0 and vid_count == 0, f"{fname}: embedded tex={tex_count}, vid={vid_count}"
    assert geom_names == [exp_name] and model_names == [exp_name] and mat_names == [exp_name], (
        f"{fname}: name mismatch geom={geom_names}, model={model_names}, mat={mat_names}"
    )

    xs, ys, zs = verts[0::3], verts[1::3], verts[2::3]
    x_min, x_max = min(xs), max(xs)
    x_span = x_max - x_min
    y_min, y_max = min(ys), max(ys)
    z_span = max(zs) - min(zs)
    assert abs(x_span - exp_x_cm) <= 2.0, f"{fname}: X_span={x_span:.2f} cm != {exp_x_cm:.1f}"
    if exp_x_min_cm is not None:
        assert abs(x_min - exp_x_min_cm) <= 1.0, f"{fname}: X_min={x_min:.2f} cm != {exp_x_min_cm:.1f}"
    if exp_x_max_cm is not None:
        assert abs(x_max - exp_x_max_cm) <= 1.0, f"{fname}: X_max={x_max:.2f} cm != {exp_x_max_cm:.1f}"
    assert abs(y_min - exp_y_min_cm) <= 1.0, f"{fname}: Y_min={y_min:.2f} cm != {exp_y_min_cm:.1f}"
    assert abs(y_max - exp_y_max_cm) <= 1.0, f"{fname}: Y_max={y_max:.2f} cm != {exp_y_max_cm:.1f}"
    assert abs(z_span - exp_z_cm) <= 2.0, f"{fname}: Z_span={z_span:.2f} cm != {exp_z_cm:.1f}"


def _verify_asset_fbx_set(
    asset_name: str,
    exp_x_cm: float,
    exp_y_min_cm: float,
    exp_y_max_cm: float,
    exp_z_cm: float,
    exp_x_min_cm: Optional[float] = None,
    exp_x_max_cm: Optional[float] = None,
) -> None:
    print(f"\n=== Verifying {asset_name} FBX Meshes & LOD Hierarchy ===")
    tri_counts: Dict[str, int] = {}
    for lod_tag, fname, exp_name in (
        ("Main", f"{asset_name}.fbx", asset_name),
        ("LOD1", f"{asset_name}_LOD1.fbx", f"{asset_name}_LOD1"),
        ("LOD2", f"{asset_name}_LOD2.fbx", f"{asset_name}_LOD2"),
    ):
        fbx_path = os.path.join(tspecs.TRACK_EXPORT_ROOT, asset_name, fname)
        assert os.path.isfile(fbx_path), f"Missing FBX: {fbx_path}"
        _verify_raw_fbx_bounds(
            fbx_path, fname, exp_name, exp_x_cm, exp_y_min_cm, exp_y_max_cm, exp_z_cm,
            exp_x_min_cm=exp_x_min_cm, exp_x_max_cm=exp_x_max_cm,
        )

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=fbx_path)
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        assert len(meshes) == 1, f"{fname}: expected 1 mesh object"
        mesh = meshes[0].data
        assert len(mesh.color_attributes) == 0, f"{fname}: unexpected vertex colors"
        assert sum(1 for p in mesh.polygons if p.area < 1e-6) == 0, f"{fname}: degenerate polygons"

        assert mesh.uv_layers.active is not None, f"{fname}: missing UVMap"
        uvs = mesh.uv_layers.active.data
        u_min, u_max = min(l.uv.x for l in uvs), max(l.uv.x for l in uvs)
        v_min, v_max = min(l.uv.y for l in uvs), max(l.uv.y for l in uvs)
        assert 0.0 <= u_min and u_max <= 1.0 and 0.0 <= v_min and v_max <= 1.0, f"{fname}: UVs out of [0,1]"

        n_verts = len(mesh.vertices)
        n_tris = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
        tri_counts[lod_tag] = n_tris
        print(
            f"  [PASS] {fname}: verts={n_verts}, tris={n_tris}, "
            f"X={exp_x_cm / 100.0:.2f}m, Z=[{exp_y_min_cm / 100.0:.2f}, {exp_y_max_cm / 100.0:+.2f}]m, "
            f"UV=[{u_min:.3f}..{u_max:.3f}, {v_min:.3f}..{v_max:.3f}], raw_cm=OK"
        )

    assert tri_counts["LOD2"] < tri_counts["LOD1"] < tri_counts["Main"], f"Invalid LOD order: {tri_counts}"
    assert tri_counts["LOD1"] < 0.5 * tri_counts["Main"], f"LOD1 {tri_counts['LOD1']} >= 50% of Main {tri_counts['Main']}"
    assert tri_counts["LOD2"] < 500, f"LOD2 {tri_counts['LOD2']} >= 500 tris"
    print(f"  [PASS] {asset_name} LOD hierarchy: Main={tri_counts['Main']} > LOD1={tri_counts['LOD1']} (<50%) > LOD2={tri_counts['LOD2']} (<500) tris")


def verify_guideway_fbxs() -> None:
    z_cm = tspecs.GUIDEWAY_LENGTH * 100.0
    _verify_asset_fbx_set(
        "SMTGuideway",
        exp_x_cm=228.0,
        exp_y_min_cm=tspecs.GUIDEWAY_SOFFIT_Z * 100.0,
        exp_y_max_cm=tspecs.GUIDEWAY_TOP_Z * 100.0,
        exp_z_cm=z_cm,
    )
    _verify_asset_fbx_set(
        "SMTConcreteBed",
        exp_x_cm=(tspecs.GUIDEWAY_SLAB_INNER_W + tspecs.GUIDEWAY_SLAB_OUTER_W) * 100.0,
        exp_y_min_cm=tspecs.GUIDEWAY_SOFFIT_Z * 100.0,
        exp_y_max_cm=tspecs.GUIDEWAY_SLAB_TOP_Z * 100.0,
        exp_z_cm=z_cm,
        exp_x_min_cm=-tspecs.GUIDEWAY_SLAB_OUTER_W * 100.0,
        exp_x_max_cm=tspecs.GUIDEWAY_SLAB_INNER_W * 100.0,
    )


def verify_train_to_guideway_clearance() -> None:
    print("\n=== Verifying Phase 1 Train-to-Guideway Wrap-Around Clearance ===")
    pocket_pts = [(x, z) for x, z, tag in train_specs.RIGHT_HALF_PROFILE if tag == "underside"]
    pocket_segs = list(zip(pocket_pts[:-1], pocket_pts[1:]))

    def seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
        vx, vz = bx - ax, bz - az
        len2 = vx * vx + vz * vz
        t = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / max(1e-9, len2)))
        return math.hypot(px - (ax + t * vx), pz - (az + t * vz))

    min_clearance = 999.0
    worst_pt = None
    beam_pts = [(rx, rz) for rx, rz, _ in tspecs.GUIDEWAY_RIGHT_PROFILE]
    for (x0, z0), (x1, z1) in zip(beam_pts[:-1], beam_pts[1:]):
        for k in range(11):
            alpha = k / 10.0
            px = x0 + alpha * (x1 - x0)
            pz = z0 + alpha * (z1 - z0)
            if pz <= 0.080 + 1e-5:
                continue
            if pz >= 0.480:
                x_wall = 1.110 + (0.600 - pz) * ((1.230 - 1.110) / (0.600 - 0.480))
            elif pz >= 0.140:
                x_wall = 1.230 + (0.480 - pz) * ((1.260 - 1.230) / (0.480 - 0.140))
            else:
                x_wall = 1.260 + (0.140 - pz) * ((1.300 - 1.260) / (0.140 - 0.080))
            assert pz < 0.600 and px < x_wall, f"Guideway point {(px, pz)} clips train pocket x_wall={x_wall:.3f}!"
            d = min(seg_dist(px, pz, a[0], a[1], b[0], b[1]) for a, b in pocket_segs)
            if d < min_clearance:
                min_clearance = d
                worst_pt = (px, pz)

    assert min_clearance >= 0.070, f"Guideway clearance {min_clearance:.3f} m < 0.070 m at {worst_pt}"
    slab_clearance = 0.080 - tspecs.GUIDEWAY_SLAB_TOP_Z
    assert slab_clearance >= 0.200, f"Concrete ballast-cover slab clearance {slab_clearance:.3f} m < 0.200 m"
    print(f"  [PASS] Train pocket vs SMTGuideway minimum air-gap clearance = {min_clearance * 100.0:.2f} cm at {worst_pt} (>= 7.0 cm); slab-to-skirt clearance = {slab_clearance * 100.0:.1f} cm")


def verify_track_icon() -> None:
    print("\n=== Verifying Dedicated Maglev Track Icon ===")
    icon_path = os.path.join(train_specs.PROJECT_ROOT, "thumbnail", "SMT_Track_Icon.png")
    if not os.path.isfile(icon_path):
        raise AssertionError(f"Missing track icon: {icon_path}")
    w, h, bd, ct, _ = read_png_info_and_blue_max(icon_path, check_blue_zero=False)
    assert (w, h) == (256, 256) and bd == 8 and ct == 6, f"{icon_path}: got {(w, h)} bd={bd} ct={ct}"
    print(f"  [PASS] thumbnail/SMT_Track_Icon.png ({w}x{h}, 8-bit RGBA)")


def main() -> None:
    verify_track_textures()
    verify_track_settings_and_layout()
    verify_guideway_fbxs()
    verify_train_to_guideway_clearance()
    verify_track_icon()
    print("\nALL PHASE 2 ROUTE B TRACK VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[FAIL] Track verification error: {exc}", file=sys.stderr)
        sys.exit(1)
