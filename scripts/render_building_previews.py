"""Render 5 high-clarity Cycles QA previews for Phase 2.2 Realistic Buildings:
  - previews/preview_station_hero_day.png
  - previews/preview_station_night.png
  - previews/preview_depot_rear_portal.png
  - previews/preview_depot_front_night.png
  - previews/preview_depot_logo_closeup.png
Run with: blender.exe -b -P scripts/render_building_previews.py
"""

from __future__ import annotations

import os
import sys

import bpy

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_building_specs as bspecs
from render_previews import (
    ensure_camera_and_lights,
    render_shot,
    set_train_emission,
    set_world_sky,
    setup_cycles,
)
from smt_specs import PROJECT_ROOT


def _set_building_emission(strength: float) -> None:
    set_train_emission(strength)
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.name.startswith("SMT"):
            continue
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                if "Emission Color" in node.inputs and node.inputs["Emission Color"].is_linked:
                    if "Emission Strength" in node.inputs:
                        node.inputs["Emission Strength"].default_value = strength


def render_station_previews(prev_dir: str) -> None:
    blend_path = os.path.join(PROJECT_ROOT, "blend", "SMT_Station_Preview.blend")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    setup_cycles(samples=48)
    cam, sun, fill = ensure_camera_and_lights()

    # 1. Station Day Hero 3/4 view highlighting 45-deg slanted open-lattice visor,
    # curved silver-green elliptical shell, horizontal flank louvers, recessed concourse, & train
    sun.data.energy = 3.2
    fill.data.energy = 1.4
    set_world_sky(is_night=False)
    _set_building_emission(0.30)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_station_hero_day.png"),
        loc=bspecs.cs2_to_blender(106.0, 28.0, 48.0),
        target=bspecs.cs2_to_blender(32.0, 12.0, -2.0),
        res_x=1600,
        res_y=960,
        lens=38.0,
    )

    # 2. Station Night 3/4 view highlighting skylight glow, concourse curtain glass, flank slats & open visor
    sun.data.energy = 0.22
    fill.data.energy = 0.45
    set_world_sky(is_night=True)
    _set_building_emission(3.6)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_station_night.png"),
        loc=bspecs.cs2_to_blender(86.0, 20.0, 44.0),
        target=bspecs.cs2_to_blender(20.0, 11.0, 0.0),
        res_x=1600,
        res_y=960,
        lens=36.0,
    )


def render_depot_previews(prev_dir: str) -> None:
    blend_path = os.path.join(PROJECT_ROOT, "blend", "SMT_Depot_Preview.blend")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    setup_cycles(samples=48)
    cam, sun, fill = ensure_camera_and_lights()

    # 3. Depot Rear Portal Day: twin track portals, royal-blue roof, teal trim & 3D SMT logo above bays
    sun.data.energy = 3.2
    fill.data.energy = 1.4
    set_world_sky(is_night=False)
    _set_building_emission(0.30)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_depot_rear_portal.png"),
        loc=bspecs.cs2_to_blender(30.0, 16.0, -122.0),
        target=bspecs.cs2_to_blender(-1.0, 5.5, -72.0),
        res_x=1600,
        res_y=960,
        lens=36.0,
    )

    # 4. Depot Front Night: recessed warm interior ribbon windows, teal coping & subtle 3D SMT logo glow
    sun.data.energy = 0.22
    fill.data.energy = 0.45
    set_world_sky(is_night=True)
    _set_building_emission(3.6)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_depot_front_night.png"),
        loc=bspecs.cs2_to_blender(34.0, 18.0, 102.0),
        target=bspecs.cs2_to_blender(0.0, 7.0, 46.0),
        res_x=1600,
        res_y=960,
        lens=35.0,
    )

    # 5. Depot Front Daylight Hero Close-up: fine CRRC vertical ribbing, recessed dark-blue windows & 3D SMT + Logo shadows
    sun.data.energy = 3.6
    fill.data.energy = 1.5
    set_world_sky(is_night=False)
    _set_building_emission(0.15)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_depot_logo_closeup.png"),
        loc=bspecs.cs2_to_blender(16.0, 13.0, 86.0),
        target=bspecs.cs2_to_blender(0.0, 8.8, 63.0),
        res_x=1600,
        res_y=960,
        lens=46.0,
    )


def main() -> None:
    prev_dir = os.path.join(PROJECT_ROOT, "previews")
    os.makedirs(prev_dir, exist_ok=True)
    render_station_previews(prev_dir)
    render_depot_previews(prev_dir)
    print("All 5 realistic Phase 2.2 building QA renders completed.")


if __name__ == "__main__":
    main()
