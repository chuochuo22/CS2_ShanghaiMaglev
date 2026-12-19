"""Headless Cycles CPU preview renderer for Route B Shallow-Plinth Guideway on Vanilla Viaduct."""

from __future__ import annotations

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as train_specs
from render_previews import (
    ensure_camera_and_lights,
    render_shot,
    set_train_emission,
    set_world_sky,
    setup_cycles,
)


def main() -> None:
    setup_cycles(samples=48)
    cam, sun, fill = ensure_camera_and_lights()
    previews_dir = os.path.join(train_specs.PROJECT_ROOT, "previews")
    os.makedirs(previews_dir, exist_ok=True)

    # Remove obsolete Route A pier render if present
    old_pier_shot = os.path.join(previews_dir, "preview_track_single_pier.png")
    if os.path.isfile(old_pier_shot):
        os.remove(old_pier_shot)

    set_world_sky(is_night=False)
    sun.data.energy = 3.8
    fill.data.energy = 18000.0
    set_train_emission(0.35)

    # 1. Hero 3/4 view of Phase 1 train gliding on Route B shallow-plinth guideway over vanilla-style viaduct deck
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_track_hero_34.png"),
        loc=(18.5, -42.0, 5.5),
        target=(0.5, -8.0, -0.8),
        res_x=1600,
        res_y=900,
        lens=36.0,
    )

    # 2. Tight front-low cross-section close-up verifying shallow plinth seating + 8 cm train skirt clearance
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_track_clearance_closeup.png"),
        loc=(4.9, -35.0, 0.35),
        target=(2.00, -27.2, 0.25),
        res_x=1600,
        res_y=900,
        lens=68.0,
    )

    # 3. Broadside viaduct shot confirming zero underside poke-through under vanilla elevated slab
    render_shot(
        cam,
        os.path.join(previews_dir, "preview_track_side_viaduct.png"),
        loc=(27.0, -5.0, -1.6),
        target=(0.0, -5.0, -1.8),
        res_x=1600,
        res_y=900,
        lens=45.0,
    )

    print("All Route B track preview renders finished.")


if __name__ == "__main__":
    main()
