"""Headless Cycles CPU preview renderer for the 5-car Shanghai Maglev (SMT) trainset."""

from __future__ import annotations

import math
import os
import sys

import bpy
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as specs


def setup_cycles(samples: int = 48) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def ensure_camera_and_lights() -> tuple:
    scene = bpy.context.scene

    # Remove any old cameras/lights
    for obj in list(scene.objects):
        if obj.type in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(obj, do_unlink=True)

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # Sun key light
    sun_data = bpy.data.lights.new("KeySun", type="SUN")
    sun_data.energy = 3.8
    sun_data.angle = math.radians(2.5)
    sun = bpy.data.objects.new("KeySun", sun_data)
    sun.rotation_euler = (math.radians(48), math.radians(15), math.radians(-130))
    scene.collection.objects.link(sun)

    # Soft fill area light
    fill_data = bpy.data.lights.new("FillLight", type="AREA")
    fill_data.energy = 18000.0
    fill_data.size = 45.0
    fill_data.color = (0.85, 0.92, 1.0)
    fill = bpy.data.objects.new("FillLight", fill_data)
    fill.location = (-35.0, -45.0, 26.0)
    look_at(fill, Vector((0.0, -25.0, 2.0)))
    scene.collection.objects.link(fill)

    return cam, sun, fill


def look_at(obj: bpy.types.Object, target: Vector) -> None:
    direction = target - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def set_world_sky(is_night: bool) -> None:
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    if is_night:
        bg.inputs["Color"].default_value = (0.012, 0.018, 0.032, 1.0)
        bg.inputs["Strength"].default_value = 0.7
    else:
        bg.inputs["Color"].default_value = (0.58, 0.72, 0.88, 1.0)
        bg.inputs["Strength"].default_value = 0.95
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def set_train_emission(strength: float) -> None:
    for mat_name in ("SMT_Shared_Mtl", "SMTEndCar_Mtl", "SMTMidCar_Mtl"):
        mat = bpy.data.materials.get(mat_name)
        if mat and mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED" and "Emission Strength" in node.inputs:
                    node.inputs["Emission Strength"].default_value = strength


def render_shot(
    cam: bpy.types.Object,
    out_path: str,
    loc: tuple,
    target: tuple,
    res_x: int,
    res_y: int,
    lens: float = 50.0,
    transparent: bool = False,
) -> None:
    scene = bpy.context.scene
    cam.data.lens = lens
    cam.data.clip_start = 0.1
    cam.data.clip_end = 500.0
    cam.location = Vector(loc)
    look_at(cam, Vector(target))

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.film_transparent = transparent
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    print(f"Rendered -> {out_path}")


def main() -> None:
    setup_cycles(samples=48)
    cam, sun, fill = ensure_camera_and_lights()
    previews_dir = os.path.join(specs.PROJECT_ROOT, "previews")
    os.makedirs(previews_dir, exist_ok=True)

    # --- DAYLIGHT SHOTS ---
    set_world_sky(is_night=False)
    sun.data.energy = 3.8
    fill.data.energy = 18000.0
    set_train_emission(0.4)  # subtle daytime running headlights

    # 1. Hero 3/4 daylight shot of 5-car train (lead nose at Y=-64.35)
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_hero_34_day.png"),
        loc=(-26.0, -82.0, 9.5),
        target=(0.0, -34.0, 2.0),
        res_x=1600,
        res_y=900,
        lens=42.0,
    )

    # 2. Nose close-up (split windshield, dual lights, SMT coupler hatch, Shanghai Transrapid text, shark-fin)
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_nose_closeup.png"),
        loc=(-6.8, -73.0, 3.2),
        target=(0.0, -60.2, 2.1),
        res_x=1600,
        res_y=900,
        lens=52.0,
    )

    # 2b. Pure 90-degree broadside nose profile matching user side station photo
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_nose_side.png"),
        loc=(-26.0, -58.2, 2.2),
        target=(0.0, -58.2, 2.1),
        res_x=1600,
        res_y=900,
        lens=85.0,
    )

    # 2c. Pure telephoto front view matching user front elevation photo
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_nose_front.png"),
        loc=(-2.5, -78.0, 2.3),
        target=(0.0, -61.5, 2.0),
        res_x=1600,
        res_y=900,
        lens=90.0,
    )

    # 3. Side profile elevation of Lead EndCar + Car2 MidCar
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_side_profile.png"),
        loc=(-42.0, -38.0, 2.3),
        target=(0.0, -38.0, 2.2),
        res_x=1600,
        res_y=900,
        lens=55.0,
    )

    # 4. Underside / rear-quarter clearance & guideway pocket shot
    # Temporarily hide guideway beam to clearly inspect underside U-channel cavity & Z=0.08m clearance
    guideway = bpy.data.objects.get("Preview_Guideway")
    if guideway:
        guideway.hide_render = True
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_underside_section.png"),
        loc=(-5.2, -69.5, 0.55),
        target=(0.0, -56.0, 0.85),
        res_x=1280,
        res_y=720,
        lens=35.0,
    )
    if guideway:
        guideway.hide_render = False

    # 5. Clean transparent thumbnail (512x512) for CS2 Asset Editor / Paradox Mods
    ground = bpy.data.objects.get("Preview_Ground")
    if ground:
        ground.hide_render = True
    if guideway:
        guideway.hide_render = True
    thumb_dir = os.path.join(specs.PROJECT_ROOT, "thumbnail")
    os.makedirs(thumb_dir, exist_ok=True)
    render_shot(
        cam,
        os.path.join(thumb_dir, "SMT_Thumbnail.png"),
        loc=(-19.5, -82.5, 6.2),
        target=(0.0, -50.5, 2.0),
        res_x=512,
        res_y=512,
        lens=44.0,
        transparent=True,
    )
    if ground:
        ground.hide_render = False
    if guideway:
        guideway.hide_render = False

    # --- NIGHT SHOT ---
    set_world_sky(is_night=True)
    sun.data.energy = 0.25
    sun.data.color = (0.55, 0.68, 1.0)
    fill.data.energy = 1500.0
    set_train_emission(5.0)  # bright headlights, taillights, and warm passenger windows

    render_shot(
        cam,
        os.path.join(previews_dir, "preview_hero_night.png"),
        loc=(-13.5, -83.5, 4.8),
        target=(0.0, -45.0, 2.0),
        res_x=1600,
        res_y=900,
        lens=40.0,
    )

    print("All preview renders finished.")


if __name__ == "__main__":
    main()
