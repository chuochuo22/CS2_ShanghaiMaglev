"""Generate realistic 256x256 transparent RGBA UI icons (2x supersampled 512x512 -> 256x256)
for Phase 2 Step 2.2 Buildings:
  - thumbnail/SMT_Station_Icon.png (Longyang Road oval-tube + 45-deg slanted visor + silver-green cladding)
  - thumbnail/SMT_Depot_Icon.png   (Stepped CRRC white-grey hall + royal-blue roof + teal trim + SMT cue)
"""

from __future__ import annotations

import math
import os
import sys
from typing import List, Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from generate_textures import write_png_rgba8
from generate_track_icon import _fill_poly
from smt_specs import PROJECT_ROOT


def _iso_project(x: float, y: float, z: float, cx: float, cy: float, scale: float) -> Tuple[float, float]:
    sx = cx + (x - z) * 0.866 * scale
    sy = cy + (x + z) * 0.44 * scale - y * scale
    return (sx, sy)


def _draw_iso_box(
    canvas: np.ndarray,
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    cx: float, cy: float, scale: float,
    col_top: Tuple[int, int, int, int],
    col_left: Tuple[int, int, int, int],
    col_right: Tuple[int, int, int, int],
) -> None:
    p = lambda x, y, z: _iso_project(x, y, z, cx, cy, scale)
    _fill_poly(canvas, [p(x1, y0, z0), p(x1, y0, z1), p(x1, y1, z1), p(x1, y1, z0)], col_right)
    _fill_poly(canvas, [p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1)], col_left)
    _fill_poly(canvas, [p(x0, y1, z0), p(x1, y1, z0), p(x1, y1, z1), p(x0, y1, z1)], col_top)


def _downsample_2x2(hi: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(hi.reshape(256, 2, 256, 2, 4).mean(axis=(1, 3))), 0, 255).astype(np.uint8)


def generate_station_icon(out_path: str) -> None:
    S = 512
    hi = np.zeros((S, S, 4), dtype=np.uint8)
    cx, cy, sc = 256.0, 290.0, 3.0

    # Ground shadow
    _fill_poly(
        hi,
        [_iso_project(-62, -2, -26, cx, cy, sc), _iso_project(62, -2, -26, cx, cy, sc),
         _iso_project(62, -2, 26, cx, cy, sc), _iso_project(-62, -2, 26, cx, cy, sc)],
        (16, 24, 34, 110),
    )
    # Recessed dark concourse hall podium
    _draw_iso_box(hi, -34, 34, 0, 12, -16, 15, cx, cy, sc, (150, 156, 162, 255), (42, 72, 98, 255), (28, 52, 74, 255))
    # Elevated viaduct & platforms
    _draw_iso_box(hi, -76, 76, 14, 19, -18, 17, cx, cy, sc, (156, 164, 170, 255), (120, 128, 134, 255), (92, 98, 105, 255))
    # Maglev train emerging out of slanted +X portal
    _draw_iso_box(hi, 52, 82, 19, 24, -2, 4, cx, cy, sc, (242, 246, 250, 255), (14, 124, 120, 255), (10, 96, 94, 255))

    # Slanted Longyang elliptical tubular shell (cool silver-green + dark louvered flank + skylight crown)
    n_arch = 12
    x_sl = lambda y_norm: 54.0 + 18.0 * y_norm
    for i in range(n_arch):
        t0, t1 = -1.0 + 2.0 * (i / n_arch), -1.0 + 2.0 * ((i + 1) / n_arch)
        z0, z1 = t0 * 21.0, t1 * 21.0
        y0n, y1n = max(0.0, 1.0 - t0 * t0), max(0.0, 1.0 - t1 * t1)
        y0, y1 = 18.0 + 19.0 * y0n, 18.0 + 19.0 * y1n
        tm = 0.5 * (t0 + t1)
        if tm > 0.65:
            col = (70, 88, 96, 255)     # Horizontal louvered dark glass flank
        else:
            col = (178, 194, 192, 255)  # Unified cool silver-green ("磁浮绿") aluminum cladding
        _fill_poly(
            hi,
            [_iso_project(-x_sl(y0n), y0, z0, cx, cy, sc), _iso_project(x_sl(y0n), y0, z0, cx, cy, sc),
             _iso_project(x_sl(y1n), y1, z1, cx, cy, sc), _iso_project(-x_sl(y1n), y1, z1, cx, cy, sc)],
            col,
        )

    # Open white/silver lattice steel visor rings projecting on +X slanted end
    for r_off in (3.0, 7.0):
        for i in range(n_arch):
            t0, t1 = -0.8 + 1.6 * (i / n_arch), -0.8 + 1.6 * ((i + 1) / n_arch)
            y0n, y1n = max(0.0, 1.0 - t0 * t0), max(0.0, 1.0 - t1 * t1)
            _fill_poly(
                hi,
                [_iso_project(x_sl(y0n) + r_off - 1.0, 18 + 19 * y0n, t0 * 21, cx, cy, sc),
                 _iso_project(x_sl(y0n) + r_off + 1.0, 18 + 19 * y0n, t0 * 21, cx, cy, sc),
                 _iso_project(x_sl(y1n) + r_off + 1.0, 18 + 19 * y1n, t1 * 21, cx, cy, sc),
                 _iso_project(x_sl(y1n) + r_off - 1.0, 18 + 19 * y1n, t1 * 21, cx, cy, sc)],
                (232, 238, 244, 255),
            )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    write_png_rgba8(out_path, _downsample_2x2(hi))
    print(f"Generated realistic station icon -> {out_path}")


def generate_depot_icon(out_path: str) -> None:
    S = 512
    hi = np.zeros((S, S, 4), dtype=np.uint8)
    cx, cy, sc = 256.0, 298.0, 3.2

    _fill_poly(
        hi,
        [_iso_project(-26, -2, -62, cx, cy, sc), _iso_project(26, -2, -62, cx, cy, sc),
         _iso_project(26, -2, 54, cx, cy, sc), _iso_project(-26, -2, 54, cx, cy, sc)],
        (16, 24, 34, 110),
    )

    # Rear guideway + emerging train BEFORE depot hall
    for x_c in (-8.5, 8.5):
        _draw_iso_box(hi, x_c - 3.2, x_c + 3.2, 0, 2.2, -70, -44, cx, cy, sc, (186, 192, 198, 255), (132, 138, 146, 255), (105, 112, 120, 255))
    _draw_iso_box(hi, 4.5, 12.5, 2.5, 7.5, -68, -42, cx, cy, sc, (245, 248, 252, 255), (14, 124, 120, 255), (10, 96, 94, 255))

    # Flanking 2-story side workshop wing (+X side) with royal-blue roof & teal fascia + dark ribbon windows
    _draw_iso_box(hi, -22, 22, 0, 16, -44, 36, cx, cy, sc, (34, 92, 178, 255), (218, 222, 226, 255), (186, 192, 198, 255))
    _draw_iso_box(hi, -22.2, 22.2, 15, 16.5, -44, 36, cx, cy, sc, (34, 92, 178, 255), (0, 112, 107, 255), (0, 88, 84, 255))
    # Dark blue-teal recessed ribbon windows on +X wing
    for y_w in (5, 10):
        _draw_iso_box(hi, 21.6, 22.2, y_w, y_w + 3.2, -40, 32, cx, cy, sc, (30, 60, 85, 255), (24, 52, 74, 255), (20, 44, 65, 255))

    # Tall Central High-Bay Hall with royal-blue roof & teal parapet coping
    _draw_iso_box(hi, -17, 17, 16, 24, -46, 36, cx, cy, sc, (38, 102, 196, 255), (226, 230, 234, 255), (196, 200, 206, 255))
    _draw_iso_box(hi, -17.2, 17.2, 23, 24.4, -46, 36, cx, cy, sc, (38, 102, 196, 255), (0, 112, 107, 255), (0, 88, 84, 255))

    # Road-facing Front Control Headhouse (CRRC white-grey fine siding + teal parapet + 2-tier dark ribbon windows + SMT badge)
    _draw_iso_box(hi, -22.5, 22.5, 0, 28, 30, 46, cx, cy, sc, (38, 102, 196, 255), (232, 236, 240, 255), (194, 198, 204, 255))
    _draw_iso_box(hi, -22.7, 22.7, 26.5, 28.2, 29.8, 46.2, cx, cy, sc, (38, 102, 196, 255), (0, 112, 107, 255), (0, 88, 84, 255))
    for y_w in (4, 11):
        _draw_iso_box(hi, -16, 16, y_w, y_w + 4.5, 45.6, 46.2, cx, cy, sc, (28, 56, 82, 255), (22, 48, 72, 255), (18, 40, 62, 255))
    # Prominent teal-green SMT emblem block on front frieze
    _draw_iso_box(hi, -8, 8, 19.5, 23.5, 45.8, 46.8, cx, cy, sc, (0, 130, 124, 255), (0, 112, 107, 255), (0, 88, 84, 255))

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    write_png_rgba8(out_path, _downsample_2x2(hi))
    print(f"Generated realistic depot icon -> {out_path}")


def main() -> None:
    thumb_dir = os.path.join(PROJECT_ROOT, "thumbnail")
    generate_station_icon(os.path.join(thumb_dir, "SMT_Station_Icon.png"))
    generate_depot_icon(os.path.join(thumb_dir, "SMT_Depot_Icon.png"))


if __name__ == "__main__":
    main()
