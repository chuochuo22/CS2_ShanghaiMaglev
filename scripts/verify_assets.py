"""Automated verification for CS2 Shanghai Maglev FBX meshes and 8-bit PBR textures."""

from __future__ import annotations

import json
import os
import re
import struct
import sys
import zlib
from typing import Dict, Tuple

import bpy
from io_scene_fbx import parse_fbx
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as specs


def read_png_info_and_blue_max(filepath: str, check_blue_zero: bool = False) -> Tuple[int, int, int, int, int]:
    """Return (width, height, bit_depth, color_type, max_blue) for a PNG file."""
    with open(filepath, "rb") as f:
        sig = f.read(8)
        if sig != b"\x89PNG\r\n\x1a\n":
            raise AssertionError(f"Invalid PNG signature: {filepath}")
        idat_parts = []
        width = height = bit_depth = color_type = -1
        while True:
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            length, tag = struct.unpack(">I4s", hdr)
            data = f.read(length)
            _crc = f.read(4)
            if tag == b"IHDR":
                width, height, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", data)
            elif tag == b"IDAT":
                idat_parts.append(data)
            elif tag == b"IEND":
                break

    max_blue = 0
    if check_blue_zero:
        import numpy as np
        raw = zlib.decompress(b"".join(idat_parts))
        arr = np.frombuffer(raw, dtype=np.uint8).reshape((height, width * 4 + 1))
        # Ensure filter type 0 or handle general check
        if not np.all(arr[:, 0] == 0):
            raise AssertionError(f"Unexpected PNG row filter in {filepath}")
        rgba = arr[:, 1:].reshape((height, width, 4))
        max_blue = int(rgba[..., 2].max())

    return width, height, bit_depth, color_type, max_blue


def verify_textures() -> None:
    print("=== Verifying Shared 2048x2048 8-bit RGBA PNG Textures ===")
    suffixes = ["BaseColor", "MaskMap", "Normal", "ControlMask", "Emissive"]
    end_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTEndCar")
    for suf in suffixes:
        path = os.path.join(end_dir, f"SMTEndCar_{suf}.png")
        if not os.path.isfile(path):
            raise AssertionError(f"Missing texture: {path}")
        w, h, bd, ct, max_b = read_png_info_and_blue_max(path, check_blue_zero=(suf == "MaskMap"))
        assert (w, h) == (2048, 2048), f"{path} size {(w, h)} != (2048, 2048)"
        assert bd == 8 and ct == 6, f"{path} format bit_depth={bd}, color_type={ct} (expected 8-bit RGBA)"
        if suf == "MaskMap":
            assert max_b == 0, f"{path} Blue channel must be strictly 0, got max={max_b}"
        print(f"  [PASS] SMTEndCar_{suf}.png ({w}x{h}, 8-bit RGBA{', MaskMap.B=0' if suf == 'MaskMap' else ''})")

    mid_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTMidCar")
    mid_pngs = [fn for fn in os.listdir(mid_dir) if fn.lower().endswith(".png")]
    assert len(mid_pngs) == 0, f"{mid_dir}: expected 0 duplicate PNGs (should share SMTEndCar), found {mid_pngs}"
    print("  [PASS] import_ready/SMTMidCar/ contains 0 duplicate PNGs (100% shared with SMTEndCar)")


def verify_raw_fbx_cm(fbx_path: str, fname: str, exp_name: str, exp_len: float, max_z_cap: float) -> None:
    """Verify raw FBX binary uses cm units, matching Material/Model/Geometry names, and zero embedded textures."""
    elem, _ = parse_fbx.parse(fbx_path)
    unit_scale = None
    lcl_scaling = None
    verts = None
    geom_names = []
    model_names = []
    mat_names = []
    tex_count = 0
    vid_count = 0

    def decode_fbx_name(raw_bytes: bytes) -> str:
        return raw_bytes.split(b"\x00")[0].decode("utf-8", errors="replace")

    def walk(node) -> None:
        nonlocal unit_scale, lcl_scaling, verts, tex_count, vid_count
        if node.id == b"Vertices":
            verts = node.props[0]
        elif node.id == b"Geometry" and len(node.props) >= 2:
            geom_names.append(decode_fbx_name(node.props[1]))
        elif node.id == b"Model" and len(node.props) >= 2:
            model_names.append(decode_fbx_name(node.props[1]))
        elif node.id == b"Material" and len(node.props) >= 2:
            mat_names.append(decode_fbx_name(node.props[1]))
        elif node.id == b"Texture":
            tex_count += 1
        elif node.id == b"Video":
            vid_count += 1
        elif node.id == b"P" and len(node.props) > 0:
            key = node.props[0]
            if key == b"UnitScaleFactor":
                unit_scale = float(node.props[4])
            elif key == b"Lcl Scaling":
                lcl_scaling = [float(x) for x in node.props[4:7]]
        for child in node.elems:
            walk(child)

    walk(elem)
    assert unit_scale is not None and abs(unit_scale - 1.0) < 1e-3, (
        f"{fname}: raw FBX UnitScaleFactor={unit_scale} != 1.0"
    )
    assert lcl_scaling is not None and all(abs(s - 1.0) < 1e-3 for s in lcl_scaling), (
        f"{fname}: raw FBX Lcl Scaling={lcl_scaling} != [1, 1, 1]"
    )
    assert tex_count == 0 and vid_count == 0, (
        f"{fname}: expected 0 embedded Texture/Video blocks, found tex={tex_count}, vid={vid_count}"
    )
    assert geom_names == [exp_name], f"{fname}: Geometry names {geom_names} != [{exp_name}]"
    assert model_names == [exp_name], f"{fname}: Model names {model_names} != [{exp_name}]"
    assert mat_names == [exp_name], f"{fname}: Material names {mat_names} != [{exp_name}]"
    assert verts is not None and len(verts) >= 9, f"{fname}: missing raw Vertices"

    xs = verts[0::3]
    ys = verts[1::3]
    zs = verts[2::3]
    x_span = max(xs) - min(xs)
    y_min = min(ys)
    y_max = max(ys)
    z_span = max(zs) - min(zs)

    assert abs(x_span - 328.0) <= 2.0, f"{fname}: raw FBX X_span={x_span:.2f} cm != 328.0"
    assert abs(y_min - 8.0) <= 0.5, f"{fname}: raw FBX Y_min={y_min:.2f} cm != 8.0"
    assert y_max <= max_z_cap * 100.0 + 0.5, f"{fname}: raw FBX Y_max={y_max:.2f} cm > {max_z_cap * 100:.1f}"
    assert abs(z_span - exp_len * 100.0) <= 5.0, (
        f"{fname}: raw FBX Z_span={z_span:.2f} cm != {exp_len * 100:.1f}"
    )


def verify_settings_json() -> None:
    print("\n=== Verifying settings.json Texture Sharing & ParseName Compliance ===")
    maps = ["BaseColor", "ControlMask", "Emissive", "MaskMap", "Normal"]
    import_root = os.path.join(specs.PROJECT_ROOT, "import_ready")
    root_entries = sorted(os.listdir(import_root))
    assert root_entries == ["SMTEndCar", "SMTMidCar"], (
        f"{import_root}: expected strictly ['SMTEndCar', 'SMTMidCar'] for clean batch import, found {root_entries}"
    )
    thumb_path = os.path.join(specs.PROJECT_ROOT, "thumbnail", "SMT_Thumbnail.png")
    assert os.path.isfile(thumb_path), f"Missing thumbnail outside import_ready: {thumb_path}"
    print("  [PASS] import_ready/ contains strictly ['SMTEndCar', 'SMTMidCar'] (zero stray files)")
    print("  [PASS] thumbnail/SMT_Thumbnail.png verified outside import_ready/")

    for prefix in ("SMTEndCar", "SMTMidCar"):
        assert "_" not in prefix, f"Asset base name '{prefix}' must NOT contain underscores for CS2 ParseName!"
        ready_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", prefix)
        pattern = re.compile(rf"^(?:{prefix}(?:_LOD[12])?(?:\.fbx|_(?:BaseColor|ControlMask|Emissive|MaskMap|Normal)\.png)|settings\.json)$")
        for fn in os.listdir(ready_dir):
            assert pattern.match(fn), f"{ready_dir}: unexpected or non-ParseName-compliant filename '{fn}'"
        settings_path = os.path.join(ready_dir, "settings.json")
        assert os.path.isfile(settings_path), f"Missing settings.json: {settings_path}"
        with open(settings_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert "sharedAssets" in data and isinstance(data["sharedAssets"], dict), (
            f"{settings_path}: missing 'sharedAssets' dict"
        )
        shared = data["sharedAssets"]
        lod_tags = ("LOD1", "LOD2") if prefix == "SMTEndCar" else ("", "LOD1", "LOD2")
        for lod_tag in lod_tags:
            for m in maps:
                key = f"{prefix}_{lod_tag}_{m}.png" if lod_tag else f"{prefix}_{m}.png"
                exp_target = f"SMTEndCar_{m}.png" if prefix == "SMTEndCar" else f"../SMTEndCar/SMTEndCar_{m}.png"
                assert shared.get(key) == exp_target, (
                    f"{settings_path}: {key} -> {shared.get(key)} != {exp_target}"
                )
                resolved = os.path.normpath(os.path.join(ready_dir, exp_target))
                assert os.path.isfile(resolved), (
                    f"{settings_path}: referenced file missing: {resolved}"
                )
        print(f"  [PASS] import_ready/{prefix}/settings.json ({len(shared)} sharedAssets verified)")


def verify_fbx_files() -> None:
    print("\n=== Verifying Complete Official CS2 Asset Package & Raw FBX Binaries ===")
    for prefix in ("SMTEndCar", "SMTMidCar"):
        ready_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", prefix)
        fbxs = sorted(fn for fn in os.listdir(ready_dir) if fn.lower().endswith(".fbx"))
        expected_fbxs = sorted([f"{prefix}.fbx", f"{prefix}_LOD1.fbx", f"{prefix}_LOD2.fbx"])
        assert fbxs == expected_fbxs, (
            f"{ready_dir}: expected {expected_fbxs}, found {fbxs}"
        )
        print(f"  [PASS] import_ready/{prefix}/ contains Main + LOD1 + LOD2: {fbxs}")

    expected_specs = [
        ("import_ready", "SMTEndCar", "SMTEndCar.fbx", "SMTEndCar", specs.END_CAR_LENGTH, 4.30),
        ("import_ready", "SMTEndCar", "SMTEndCar_LOD1.fbx", "SMTEndCar_LOD1", specs.END_CAR_LENGTH, 4.30),
        ("import_ready", "SMTEndCar", "SMTEndCar_LOD2.fbx", "SMTEndCar_LOD2", specs.END_CAR_LENGTH, 4.10),
        ("import_ready", "SMTMidCar", "SMTMidCar.fbx", "SMTMidCar", specs.MID_CAR_LENGTH, 4.10),
        ("import_ready", "SMTMidCar", "SMTMidCar_LOD1.fbx", "SMTMidCar_LOD1", specs.MID_CAR_LENGTH, 4.10),
        ("import_ready", "SMTMidCar", "SMTMidCar_LOD2.fbx", "SMTMidCar_LOD2", specs.MID_CAR_LENGTH, 4.10),
    ]

    tri_counts: Dict[str, Dict[str, int]] = {"SMTEndCar": {}, "SMTMidCar": {}}

    for root_sub, prefix, fname, exp_name, exp_len, max_z_cap in expected_specs:
        fbx_path = os.path.join(specs.PROJECT_ROOT, root_sub, prefix, fname)
        if not os.path.isfile(fbx_path):
            raise AssertionError(f"Missing FBX: {fbx_path}")

        verify_raw_fbx_cm(fbx_path, fname, exp_name, exp_len, max_z_cap)

        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=fbx_path)

        objs = list(bpy.context.scene.objects)
        meshes = [o for o in objs if o.type == "MESH"]
        non_meshes = [o for o in objs if o.type != "MESH"]
        assert len(meshes) == 1, f"{fname}: expected 1 mesh object, got {len(meshes)}"
        assert len(non_meshes) == 0, f"{fname}: stray non-mesh objects found: {[o.name for o in non_meshes]}"

        obj = meshes[0]
        mesh = obj.data
        assert len(mesh.color_attributes) == 0, f"{fname}: unexpected vertex color attributes {list(mesh.color_attributes.keys())}"
        zero_polys = sum(1 for p in mesh.polygons if p.area < 1e-6)
        assert zero_polys == 0, f"{fname}: found {zero_polys} degenerate zero-area polygons"
        n_verts = len(mesh.vertices)
        n_tris = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
        assert n_verts < 65536, f"{fname}: vertex count {n_verts} exceeds CS2 65536 limit!"

        # World-space bounding box
        mat_w = obj.matrix_world
        corners = [mat_w @ Vector(v.co) for v in mesh.vertices]
        xs = [p.x for p in corners]
        ys = [p.y for p in corners]
        zs = [p.z for p in corners]
        width = max(xs) - min(xs)
        length = max(ys) - min(ys)
        z_min = min(zs)
        z_max = max(zs)

        assert abs(length - exp_len) <= 0.05, f"{fname}: length {length:.3f} != expected {exp_len:.3f}"
        assert width <= 3.30, f"{fname}: width {width:.3f} > 3.30 m (CS2 subway platform clearance limit)"
        assert z_min >= 0.07, f"{fname}: z_min {z_min:.3f} < 0.07 m (risk of CS2 auto-wheel detection)"
        assert z_max <= max_z_cap, f"{fname}: z_max {z_max:.3f} > {max_z_cap:.2f} m (CS2 subway tunnel clearance limit)"

        # UV bounds check
        assert mesh.uv_layers.active is not None, f"{fname}: missing UV map!"
        uvs = mesh.uv_layers.active.data
        u_min = min(l.uv.x for l in uvs)
        u_max = max(l.uv.x for l in uvs)
        v_min = min(l.uv.y for l in uvs)
        v_max = max(l.uv.y for l in uvs)
        assert 0.0 <= u_min and u_max <= 1.0, f"{fname}: U out of [0,1]: [{u_min:.4f}, {u_max:.4f}]"
        assert 0.0 <= v_min and v_max <= 1.0, f"{fname}: V out of [0,1]: [{v_min:.4f}, {v_max:.4f}]"

        lod_tag = "Main" if "LOD" not in fname else ("LOD1" if "LOD1" in fname else "LOD2")
        tri_counts[prefix][lod_tag] = n_tris

        print(
            f"  [PASS] {fname}: verts={n_verts}, tris={n_tris}, "
            f"dim=({width:.2f}W x {length:.3f}L x {z_max - z_min:.2f}H), "
            f"Z=[{z_min:.3f}, {z_max:.3f}], UV=[{u_min:.3f}..{u_max:.3f}, {v_min:.3f}..{v_max:.3f}], raw_cm=OK"
        )

    for prefix, counts in tri_counts.items():
        assert counts["LOD2"] < counts["LOD1"] < counts["Main"], (
            f"{prefix}: LOD triangle progression invalid: {counts}"
        )
        assert counts["LOD1"] < 0.5 * counts["Main"], (
            f"{prefix}: LOD1 {counts['LOD1']} must be < 50% of Main {counts['Main']}"
        )
        assert counts["LOD2"] < 500, (
            f"{prefix}: LOD2 {counts['LOD2']} must be < 500 tris"
        )
        print(f"  [PASS] {prefix} LOD hierarchy: Main={counts['Main']} > LOD1={counts['LOD1']} (<50%) > LOD2={counts['LOD2']} (<500) tris")


def main() -> None:
    verify_textures()
    verify_settings_json()
    verify_fbx_files()
    print("\nALL VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[FAIL] Verification error: {exc}", file=sys.stderr)
        sys.exit(1)
