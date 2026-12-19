"""Render 5 additional daylight multi-angle turnaround views for SMTStation and SMTDepot
without modifying any exported FBX or texture assets.
Run with: blender.exe -b -P scripts/render_building_turnaround.py
"""

from __future__ import annotations

import os
import sys

import bpy

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_building_specs as bspecs
from render_building_previews import _set_building_emission
from render_previews import (
    ensure_camera_and_lights,
    render_shot,
    set_world_sky,
    setup_cycles,
)
from smt_specs import PROJECT_ROOT


def render_station_turnaround(prev_dir: str) -> None:
    blend_path = os.path.join(PROJECT_ROOT, "blend", "SMT_Station_Preview.blend")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    setup_cycles(samples=32)
    cam, sun, fill = ensure_camera_and_lights()
    sun.data.energy = 3.2
    fill.data.energy = 1.5
    set_world_sky(is_night=False)
    _set_building_emission(0.25)

    # 1. Rear-left 3/4 view (-X visor, -Z rear flank & concourse, opposite roof slope)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_station_rear_34.png"),
        loc=bspecs.cs2_to_blender(-106.0, 28.0, -52.0),
        target=bspecs.cs2_to_blender(-24.0, 12.0, -2.0),
        res_x=1280,
        res_y=768,
        lens=38.0,
    )

    # 2. High bird's-eye overview showing full symmetric roof & both 45-deg slanted visors
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_station_top_birdseye.png"),
        loc=bspecs.cs2_to_blender(18.0, 115.0, 72.0),
        target=bspecs.cs2_to_blender(0.0, 11.0, -2.0),
        res_x=1280,
        res_y=768,
        lens=34.0,
    )

    # 3. Front street-side entrance elevation (projected Glass Atrium Pavilion, marquee, WE blank fascia & shell)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_station_front_elev.png"),
        loc=bspecs.cs2_to_blender(-28.0, 12.0, 62.0),
        target=bspecs.cs2_to_blender(0.0, 6.0, 12.0),
        res_x=1280,
        res_y=768,
        lens=36.0,
    )


def render_depot_turnaround(prev_dir: str) -> None:
    blend_path = os.path.join(PROJECT_ROOT, "blend", "SMT_Depot_Preview.blend")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    setup_cycles(samples=32)
    cam, sun, fill = ensure_camera_and_lights()
    sun.data.energy = 3.2
    fill.data.energy = 1.5
    set_world_sky(is_night=False)
    _set_building_emission(0.25)

    # 4. Front-west 3/4 daylight view (control wing + west 2-story wing + 3D SMT Logo)
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_depot_front_day.png"),
        loc=bspecs.cs2_to_blender(-34.0, 18.0, 102.0),
        target=bspecs.cs2_to_blender(0.0, 7.0, 46.0),
        res_x=1280,
        res_y=768,
        lens=35.0,
    )

    # 5. High bird's-eye overview showing stepped complex, royal-blue roof, wings & both ends
    render_shot(
        cam,
        os.path.join(prev_dir, "preview_depot_top_birdseye.png"),
        loc=bspecs.cs2_to_blender(62.0, 76.0, -18.0),
        target=bspecs.cs2_to_blender(0.0, 5.0, -10.0),
        res_x=1280,
        res_y=768,
        lens=32.0,
    )


def main() -> None:
    prev_dir = os.path.join(PROJECT_ROOT, "previews")
    os.makedirs(prev_dir, exist_ok=True)
    render_station_turnaround(prev_dir)
    render_depot_turnaround(prev_dir)
    print("All 5 multi-angle turnaround renders completed.")


if __name__ == "__main__":
    main()
