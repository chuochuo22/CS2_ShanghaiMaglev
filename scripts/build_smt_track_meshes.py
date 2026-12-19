"""Build CS2-ready Route B SMTGuideway meshes/LODs and export FBX 2018 in headless Blender 4.2."""

from __future__ import annotations

import json
import math
import os
import shutil
import sys
from typing import List, Optional, Tuple

import bpy
import bmesh
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as train_specs
import smt_track_specs as tspecs
from build_smt_meshes import (
    clear_scene,
    create_clean_export_material,
    create_cs2_preview_material,
    export_single_fbx,
)


def create_track_preview_material(name: str, tex_dir: str, prefix: str) -> bpy.types.Material:
    """Create Cycles Principled BSDF material for the 4-map track texture set (no Emissive)."""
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
        if not os.path.isfile(path):
            return None
        img = bpy.data.images.load(path, check_existing=True)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        return img

    bc = load_tex("BaseColor", False)
    if bc:
        n_bc = nt.nodes.new("ShaderNodeTexImage")
        n_bc.image = bc
        n_bc.location = (-350, 300)
        nt.links.new(n_bc.outputs["Color"], bsdf.inputs["Base Color"])

    mm = load_tex("MaskMap", True)
    if mm:
        n_mm = nt.nodes.new("ShaderNodeTexImage")
        n_mm.image = mm
        n_mm.location = (-350, 40)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-80, 60)
        nt.links.new(n_mm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Red"], bsdf.inputs["Metallic"])
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        inv.location = (-80, -100)
        nt.links.new(n_mm.outputs["Alpha"], inv.inputs[1])
        nt.links.new(inv.outputs["Value"], bsdf.inputs["Roughness"])

    nm = load_tex("Normal", True)
    if nm:
        n_nm = nt.nodes.new("ShaderNodeTexImage")
        n_nm.image = nm
        n_nm.location = (-350, -240)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-40, -240)
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(n_nm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _finalize_bmesh_to_object(
    bm: bmesh.types.BMesh,
    name: str,
    mat: bpy.types.Material,
    sharp_deg: float = 30.0,
) -> bpy.types.Object:
    """Weld coincident verts, split sharp edges, clamp UVs, and return a zero-transform object."""
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    zero_faces = [f for f in bm.faces if f.calc_area() < 1e-6]
    if zero_faces:
        bmesh.ops.delete(bm, geom=zero_faces, context="FACES")

    thresh = math.radians(sharp_deg)
    bm.edges.ensure_lookup_table()
    for e in bm.edges:
        if len(e.link_faces) == 2:
            n0, n1 = e.link_faces[0].normal, e.link_faces[1].normal
            if n0.length > 0 and n1.length > 0 and n0.angle(n1, 0.0) > thresh:
                e.smooth = False

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if mesh.uv_layers.active:
        for uv_loop in mesh.uv_layers.active.data:
            uv_loop.uv.x = max(0.001, min(0.999, uv_loop.uv.x))
            uv_loop.uv.y = max(0.000, min(1.000, uv_loop.uv.y))

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)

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


def _guideway_quad_uvs(
    p00: Tuple[float, float, float, str],
    p10: Tuple[float, float, float, str],
    p11: Tuple[float, float, float, str],
    p01: Tuple[float, float, float, str],
    idx0: int,
    idx1: int,
) -> List[Tuple[float, float]]:
    """Map narrow 16-pt T-guideway loft quads onto 4-column V-periodic atlas (V=longitudinal)."""
    pts = (p00, p10, p11, p01)
    half_len = tspecs.GUIDEWAY_HALF_LEN
    length = tspecs.GUIDEWAY_LENGTH
    pair = {idx0, idx1}

    if pair <= {7, 8, 9}:
        rect = tspecs.TRACK_UV_ATLAS["guideway_top"]
        return [rect.map_uv(0.5 + p[0] / 2.080, (p[1] + half_len) / length) for p in pts]

    if pair <= {0, 1, 15}:
        rect = tspecs.TRACK_UV_ATLAS["stator_under"]
        return [rect.map_uv(0.08 + 0.24 * (abs(p[0]) / tspecs.GUIDEWAY_BASE_HALF_W), (p[1] + half_len) / length) for p in pts]

    if pair in ({4, 5}, {11, 12}):
        rect = tspecs.TRACK_UV_ATLAS["stator_under"]
        return [
            rect.map_uv(
                0.48 + 0.46 * max(0.0, min(1.0, (abs(p[0]) - 0.900) / 0.240)),
                (p[1] + half_len) / length,
            )
            for p in pts
        ]

    rect = tspecs.TRACK_UV_ATLAS["guideway_side"]
    z_span = tspecs.GUIDEWAY_TOP_Z - tspecs.GUIDEWAY_SOFFIT_Z
    return [
        rect.map_uv((p[2] - tspecs.GUIDEWAY_SOFFIT_Z) / z_span, (p[1] + half_len) / length)
        for p in pts
    ]


def _concrete_bed_quad_uvs(
    p00: Tuple[float, float, float, str],
    p10: Tuple[float, float, float, str],
    p11: Tuple[float, float, float, str],
    p01: Tuple[float, float, float, str],
    k: int,
) -> List[Tuple[float, float]]:
    """Map 4-pt concrete ballast-cover slab faces onto 4-column V-periodic atlas (V=longitudinal)."""
    pts = (p00, p10, p11, p01)
    half_len = tspecs.GUIDEWAY_HALF_LEN
    length = tspecs.GUIDEWAY_LENGTH

    slab_w = tspecs.GUIDEWAY_SLAB_INNER_W + tspecs.GUIDEWAY_SLAB_OUTER_W

    if k == 1:
        # Top horizontal face (Z=-0.130): dedicated darker weathered concrete_bed column
        rect = tspecs.TRACK_UV_ATLAS["concrete_bed"]
        return [
            rect.map_uv(
                max(0.0, min(1.0, (p[0] + tspecs.GUIDEWAY_SLAB_OUTER_W) / slab_w)),
                (p[1] + half_len) / length,
            )
            for p in pts
        ]

    if k in (0, 2):
        # Vertical outer side rims: edge band of concrete_bed column
        rect = tspecs.TRACK_UV_ATLAS["concrete_bed"]
        return [
            rect.map_uv(
                0.02 + 0.06 * max(0.0, min(1.0, (p[2] - tspecs.GUIDEWAY_SOFFIT_Z) / 0.120)),
                (p[1] + half_len) / length,
            )
            for p in pts
        ]

    # Bottom face (Z=-0.250): concrete soffit band of stator_under column
    rect = tspecs.TRACK_UV_ATLAS["stator_under"]
    return [rect.map_uv(0.08 + 0.24 * max(0.0, min(1.0, (p[0] + tspecs.GUIDEWAY_SLAB_OUTER_W) / slab_w)), (p[1] + half_len) / length) for p in pts]


def build_guideway_object(name: str, lod_level: int, mat: bpy.types.Material) -> bpy.types.Object:
    n_bays = 24 if lod_level == 0 else (12 if lod_level == 1 else 8)
    keep_idx = tspecs.reduce_guideway_indices(lod_level)
    n_pts = len(keep_idx)

    ys = [
        -tspecs.GUIDEWAY_HALF_LEN + tspecs.GUIDEWAY_LENGTH * (i / n_bays)
        for i in range(n_bays + 1)
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    rings_data = []
    rings_verts = []
    for y_val in ys:
        full_c = tspecs.build_guideway_contour(y_val)
        sub_c = [full_c[i] for i in keep_idx]
        rings_data.append(sub_c)
        rings_verts.append([bm.verts.new(Vector((pt[0], pt[1], pt[2]))) for pt in sub_c])

    for r in range(len(ys) - 1):
        d0, d1 = rings_data[r], rings_data[r + 1]
        v0, v1 = rings_verts[r], rings_verts[r + 1]
        for k in range(n_pts):
            k_next = (k + 1) % n_pts
            idx0, idx1 = keep_idx[k], keep_idx[k_next]
            f = bm.faces.new((v0[k], v0[k_next], v1[k_next], v1[k]))
            f.smooth = True
            uvs = _guideway_quad_uvs(d0[k], d0[k_next], d1[k_next], d1[k], idx0, idx1)
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv

    return _finalize_bmesh_to_object(bm, name, mat, sharp_deg=30.0)


def build_concrete_bed_object(name: str, lod_level: int, mat: bpy.types.Material) -> bpy.types.Object:
    """Build 64.0 m x 4.00 m concrete ballast-cover slab (used with RequireClear=true in switches)."""
    n_bays = 24 if lod_level == 0 else (10 if lod_level == 1 else 6)
    ys = [
        -tspecs.GUIDEWAY_HALF_LEN + tspecs.GUIDEWAY_LENGTH * (i / n_bays)
        for i in range(n_bays + 1)
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    rings_data = []
    rings_verts = []
    for y_val in ys:
        c = tspecs.build_concrete_bed_contour(y_val)
        rings_data.append(c)
        rings_verts.append([bm.verts.new(Vector((pt[0], pt[1], pt[2]))) for pt in c])

    for r in range(len(ys) - 1):
        d0, d1 = rings_data[r], rings_data[r + 1]
        v0, v1 = rings_verts[r], rings_verts[r + 1]
        for k in range(4):
            kn = (k + 1) % 4
            f = bm.faces.new((v0[k], v0[kn], v1[kn], v1[k]))
            f.smooth = False
            uvs = _concrete_bed_quad_uvs(d0[k], d0[kn], d1[kn], d1[k], k)
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv

    return _finalize_bmesh_to_object(bm, name, mat, sharp_deg=30.0)


def write_guideway_settings_json(asset_dir: str) -> None:
    """Write official CS2 settings.json with Curved materialTemplate + sharedAssets for LOD1/LOD2."""
    maps = ["BaseColor", "ControlMask", "MaskMap", "Normal"]
    shared = {}
    for lod_tag in ("LOD1", "LOD2"):
        for m in maps:
            shared[f"SMTGuideway_{lod_tag}_{m}.png"] = f"SMTGuideway_{m}.png"
    settings_path = os.path.join(asset_dir, "settings.json")
    payload = {
        "SurfacePostProcessor": {
            "materialTemplate": "Curved",
        },
        "sharedAssets": shared,
    }
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Wrote {settings_path} (materialTemplate=Curved, {len(shared)} sharedAssets)")


def write_concrete_bed_settings_json(asset_dir: str) -> None:
    """Write official CS2 settings.json sharing all 4 maps from ../SMTGuideway/ with zero duplicate PNGs."""
    maps = ["BaseColor", "ControlMask", "MaskMap", "Normal"]
    shared = {}
    for prefix_tag in ("SMTConcreteBed", "SMTConcreteBed_LOD1", "SMTConcreteBed_LOD2"):
        for m in maps:
            shared[f"{prefix_tag}_{m}.png"] = f"../SMTGuideway/SMTGuideway_{m}.png"
    settings_path = os.path.join(asset_dir, "settings.json")
    payload = {
        "SurfacePostProcessor": {
            "materialTemplate": "Curved",
        },
        "sharedAssets": shared,
    }
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Wrote {settings_path} (materialTemplate=Curved, {len(shared)} cross-folder sharedAssets)")


def _add_vanilla_mock_viaduct(y0: float, y1: float) -> None:
    """Create a realistic vanilla-style flat concrete elevated Subway deck & center piers for visual QA."""
    bm = bmesh.new()
    # Flat vanilla viaduct slab matching Subway Shoulder 2: X in [-5.40, +5.40], inner curb +-5.00, bottom Z=-1.15 m
    profile = [
        (-5.40, -0.35), (-4.40, -1.15), (4.40, -1.15), (5.40, -0.35),
        (5.40,  0.26), (5.00,  0.26), (5.00, -0.08),
        (-5.00, -0.08), (-5.00,  0.26), (-5.40,  0.26),
    ]
    vf = [bm.verts.new(Vector((x, y0, z))) for x, z in profile]
    vb = [bm.verts.new(Vector((x, y1, z))) for x, z in profile]
    for i in range(len(profile)):
        j = (i + 1) % len(profile)
        bm.faces.new((vf[i], vf[j], vb[j], vb[i]))
    bm.faces.new(list(reversed(vf)))
    bm.faces.new(vb)

    # Vanilla center support pillars spaced every 24.768 m under slab soffit (-1.15 -> -10.0 m)
    for y_p in (-24.768, 0.0, 24.768):
        p_bot = [
            bm.verts.new(Vector((-1.35, y_p - 0.85, -10.00))),
            bm.verts.new(Vector(( 1.35, y_p - 0.85, -10.00))),
            bm.verts.new(Vector(( 1.35, y_p + 0.85, -10.00))),
            bm.verts.new(Vector((-1.35, y_p + 0.85, -10.00))),
        ]
        p_top = [
            bm.verts.new(Vector((-2.20, y_p - 0.95, -1.12))),
            bm.verts.new(Vector(( 2.20, y_p - 0.95, -1.12))),
            bm.verts.new(Vector(( 2.20, y_p + 0.95, -1.12))),
            bm.verts.new(Vector((-2.20, y_p + 0.95, -1.12))),
        ]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((p_bot[k], p_bot[kn], p_top[kn], p_top[k]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Mock_Vanilla_Subway_Viaduct")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("Mock_Vanilla_Subway_Viaduct", mesh)
    bpy.context.collection.objects.link(obj)
    mat = bpy.data.materials.new("Mock_Vanilla_Concrete")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.42, 0.43, 0.45, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.86
    obj.data.materials.append(mat)


def build_train_on_guideway_preview_blend() -> None:
    """Assemble Phase 1 SMT train perched on Route B shallow-plinth guideway + vanilla-style flat viaduct."""
    clear_scene()
    track_tex_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    train_tex_dir = os.path.join(train_specs.PROJECT_ROOT, "import_ready", "SMTEndCar")

    track_mat = create_track_preview_material("SMT_Track_Preview_Mtl", track_tex_dir, "SMTGuideway")
    train_mat = create_cs2_preview_material("SMT_Shared_Mtl", train_tex_dir, "SMTEndCar")

    # 1. Mock vanilla flat Subway viaduct deck (sits directly underneath guideway + concrete bed)
    _add_vanilla_mock_viaduct(-tspecs.GUIDEWAY_HALF_LEN, tspecs.GUIDEWAY_HALF_LEN)

    # 2. Two parallel 64.0 m Route B SMTGuideway beams + asymmetric 5.05 m SMTConcreteBed slabs (X = -2.00 m & +2.00 m)
    for x_track in (-2.00, 2.00):
        side = "L" if x_track < 0 else "R"
        rot_z = 0.0 if x_track < 0 else math.pi
        g_obj = build_guideway_object(f"Guideway_{side}_0", 0, track_mat)
        g_obj.location = (x_track, 0.0, 0.0)
        g_obj.rotation_euler = (0.0, 0.0, rot_z)
        b_obj = build_concrete_bed_object(f"ConcreteBed_{side}_0", 0, track_mat)
        b_obj.location = (x_track, 0.0, 0.0)
        b_obj.rotation_euler = (0.0, 0.0, rot_z)

    # 3. Actual Phase 1 Lead EndCar + MidCar hovering cleanly on the right-hand guideway (X = +2.00 m)
    end_fbx = os.path.join(train_specs.PROJECT_ROOT, "import_ready", "SMTEndCar", "SMTEndCar.fbx")
    mid_fbx = os.path.join(train_specs.PROJECT_ROOT, "import_ready", "SMTMidCar", "SMTMidCar.fbx")

    for fbx_path, name, y_pos in (
        (end_fbx, "SMT_Preview_LeadEndCar", -14.70),
        (mid_fbx, "SMT_Preview_MidCar", 11.282),
    ):
        bpy.ops.import_scene.fbx(filepath=fbx_path)
        car = bpy.context.selected_objects[0]
        car.name = name
        car.data.materials.clear()
        car.data.materials.append(train_mat)
        car.location = (2.00, y_pos, 0.0)

    # 4. Ground plane at Z = -10.00 m
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, -10.0))
    ground = bpy.context.active_object
    ground.name = "Preview_Viaduct_Ground"
    ground.scale = (260.0, 260.0, 1.0)
    g_mat = bpy.data.materials.new("Viaduct_Ground_Mat")
    g_mat.use_nodes = True
    bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.14, 0.15, 0.17, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.80
    ground.data.materials.append(g_mat)

    blend_path = os.path.join(train_specs.PROJECT_ROOT, "blend", "SMT_Train_On_Guideway_Preview.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved Route B train-on-guideway preview scene -> {blend_path}")


def main() -> None:
    clear_scene()
    g_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    b_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTConcreteBed")
    os.makedirs(b_dir, exist_ok=True)

    # Remove unneeded custom pier folders for Route B (reuses vanilla CS2 Subway bridges & pillars)
    for obsolete in ("SMTPillar", "SMTSinglePillar"):
        obs_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, obsolete)
        if os.path.isdir(obs_dir):
            shutil.rmtree(obs_dir)
            print(f"Removed obsolete Route A pier folder -> {obs_dir}")

    # Remove any stray PNGs from SMTConcreteBed/ (strictly shares ../SMTGuideway/ textures)
    for fn in os.listdir(b_dir):
        if fn.lower().endswith(".png"):
            os.remove(os.path.join(b_dir, fn))

    configs = [
        ("SMTGuideway", 0, build_guideway_object, os.path.join(g_dir, "SMTGuideway.fbx"), 0.0),
        ("SMTGuideway_LOD1", 1, build_guideway_object, os.path.join(g_dir, "SMTGuideway_LOD1.fbx"), 6.0),
        ("SMTGuideway_LOD2", 2, build_guideway_object, os.path.join(g_dir, "SMTGuideway_LOD2.fbx"), 12.0),
        ("SMTConcreteBed", 0, build_concrete_bed_object, os.path.join(b_dir, "SMTConcreteBed.fbx"), 18.0),
        ("SMTConcreteBed_LOD1", 1, build_concrete_bed_object, os.path.join(b_dir, "SMTConcreteBed_LOD1.fbx"), 24.0),
        ("SMTConcreteBed_LOD2", 2, build_concrete_bed_object, os.path.join(b_dir, "SMTConcreteBed_LOD2.fbx"), 30.0),
    ]

    for obj_name, lod, builder_fn, fbx_path, x_off in configs:
        mat = create_clean_export_material(obj_name)
        obj = builder_fn(obj_name, lod, mat)
        export_single_fbx(obj, fbx_path)
        obj.location = (x_off, 0.0, 0.0)
        print(f"Built & exported {obj_name} -> {fbx_path}")

    write_guideway_settings_json(g_dir)
    write_concrete_bed_settings_json(b_dir)

    assets_blend = os.path.join(train_specs.PROJECT_ROOT, "blend", "SMT_Track_Assets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=assets_blend)
    print(f"Saved track assets blend -> {assets_blend}")

    build_train_on_guideway_preview_blend()


if __name__ == "__main__":
    main()
