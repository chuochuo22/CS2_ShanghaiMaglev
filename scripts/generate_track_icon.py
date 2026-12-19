"""Generate a crisp 256x256 8-bit RGBA transparent icon for SMTDoubleMaglevTrack."""

from __future__ import annotations

import os
import sys
from typing import List, Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as train_specs
from generate_textures import write_png_rgba8


def _fill_poly(
    canvas: np.ndarray,
    pts: List[Tuple[float, float]],
    color: Tuple[int, int, int, int],
) -> None:
    """Scanline polygon fill with painter's alpha compositing on uint8 RGBA canvas."""
    h, w, _ = canvas.shape
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    min_x = max(0, int(np.floor(min(xs))))
    max_x = min(w - 1, int(np.ceil(max(xs))))
    min_y = max(0, int(np.floor(min(ys))))
    max_y = min(h - 1, int(np.ceil(max(ys))))
    if max_x < min_x or max_y < min_y:
        return

    yy, xx = np.mgrid[min_y : max_y + 1, min_x : max_x + 1]
    px = xx.astype(np.float32) + 0.5
    py = yy.astype(np.float32) + 0.5

    inside = np.zeros_like(px, dtype=bool)
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        cond = (y1 > py) != (y2 > py)
        denom = (y2 - y1) if abs(y2 - y1) > 1e-6 else 1e-6
        x_int = (x2 - x1) * (py - y1) / denom + x1
        inside ^= cond & (px < x_int)

    if not np.any(inside):
        return

    src_rgb = np.array(color[:3], dtype=np.float32)
    src_a = color[3] / 255.0
    sub = canvas[min_y : max_y + 1, min_x : max_x + 1].astype(np.float32)
    dst_rgb = sub[..., :3]
    dst_a = sub[..., 3] / 255.0

    out_a = src_a + dst_a * (1.0 - src_a)
    safe_a = np.where(out_a > 1e-5, out_a, 1.0)
    out_rgb = (src_rgb * src_a + dst_rgb * dst_a[..., None] * (1.0 - src_a)) / safe_a[..., None]

    sub_out = sub.copy()
    sub_out[inside, :3] = np.clip(np.rint(out_rgb[inside]), 0, 255)
    sub_out[inside, 3] = np.clip(np.rint(out_a[inside] * 255.0), 0, 255)
    canvas[min_y : max_y + 1, min_x : max_x + 1] = sub_out.astype(np.uint8)


def _proj(wx: float, wy: float, wz: float) -> Tuple[float, float]:
    """CS2-style isometric projection onto 512x512 canvas (supersampled 2x)."""
    # wx: lateral width (m), wy: longitudinal track run (m), wz: vertical height (m)
    sx = 256.0 + wx * 22.0 + wy * 16.5
    sy = 278.0 + wx * 12.2 - wy * 9.5 - wz * 28.0
    return (sx, sy)


def _draw_extruded_profile(
    canvas: np.ndarray,
    profile_xz: List[Tuple[float, float, Tuple[int, int, int, int]]],
    y0: float,
    y1: float,
    face_colors: dict,
    front_color: Tuple[int, int, int, int],
) -> None:
    """Draw extruded 3D prism along [y0, y1] back-to-front with crisp shading."""
    # Draw side quads ordered roughly back-to-front for isometric view (+y is back-right, +x is front-right)
    n = len(profile_xz)
    # Build quads with centroid depth for painter's sort
    quads = []
    for i in range(n):
        j = (i + 1) % n
        x0, z0, _ = profile_xz[i]
        x1, z1, _ = profile_xz[j]
        cx = 0.5 * (x0 + x1)
        cz = 0.5 * (z0 + z1)
        # Depth towards viewer (+x and -y are closer to camera; +z is closer)
        depth = -cx * 0.65 + (y0 + y1) * 0.5 * 0.65 - cz * 0.45
        col = face_colors.get(i, (160, 165, 172, 255))
        pts = [_proj(x0, y1, z0), _proj(x1, y1, z1), _proj(x1, y0, z1), _proj(x0, y0, z0)]
        quads.append((depth, pts, col))

    # Draw faces sorted farthest first
    quads.sort(key=lambda item: item[0], reverse=True)
    for _, pts, col in quads:
        _fill_poly(canvas, pts, col)

    # Front cross-section cap at y = y0 (facing camera bottom-left)
    front_pts = [_proj(x, y0, z) for x, z, _ in profile_xz]
    _fill_poly(canvas, front_pts, front_color)


def generate_track_icon() -> str:
    ss_size = 512
    canvas = np.zeros((ss_size, ss_size, 4), dtype=np.uint8)

    y_back = 6.2
    y_front = -6.2

    # 1. Soft drop shadow underneath viaduct deck
    shadow_pts = [
        _proj(-5.0, y_back, -1.55),
        _proj(5.0, y_back, -1.55),
        _proj(5.0, y_front, -1.55),
        _proj(-5.0, y_front, -1.55),
    ]
    _fill_poly(canvas, shadow_pts, (12, 18, 28, 70))

    # 2. Clean concrete double-track viaduct slab + shallow edge curbs
    viaduct_pts = [
        (-4.35, -0.75, None),
        (4.35, -0.75, None),
        (4.65, -0.25, None),
        (4.65, 0.08, None),
        (4.30, 0.08, None),
        (4.30, -0.15, None),
        (-4.30, -0.15, None),
        (-4.30, 0.08, None),
        (-4.65, 0.08, None),
        (-4.65, -0.25, None),
    ]
    viaduct_faces = {
        0: (100, 106, 114, 255),  # underside
        1: (132, 138, 146, 255),  # right bevel
        2: (146, 152, 160, 255),  # right outer wall
        3: (212, 217, 224, 255),  # right curb top
        4: (138, 144, 152, 255),  # right curb inner
        5: (192, 198, 206, 255),  # main concrete bed top
        6: (172, 178, 186, 255),  # left curb inner
        7: (212, 217, 224, 255),  # left curb top
        8: (118, 124, 132, 255),  # left outer wall
        9: (96, 102, 110, 255),   # left bevel
    }
    _draw_extruded_profile(
        canvas,
        viaduct_pts,
        y_front,
        y_back,
        viaduct_faces,
        front_color=(148, 154, 162, 255),
    )

    # 3. Concrete deck center dividing seam line
    center_line = [
        _proj(-0.08, y_back, -0.145),
        _proj(0.08, y_back, -0.145),
        _proj(0.08, y_front, -0.145),
        _proj(-0.08, y_front, -0.145),
    ]
    _fill_poly(canvas, center_line, (152, 158, 166, 255))

    # 4. Double Maglev Concrete T-Guideways at X = -2.00 m (farther) and X = +2.00 m (closer)
    for cx in (-2.00, 2.00):
        # Precast ballast-cover slab + T-guideway plinth + long-stator wing
        g_pts = [
            (cx - 1.65, -0.15, None),  # 0 bottom
            (cx + 1.65, -0.15, None),  # 1 right rim
            (cx + 1.65, -0.02, None),  # 2 slab top R
            (cx + 0.92, -0.02, None),  # 3 plinth R
            (cx + 0.85,  0.34, None),  # 4 neck R
            (cx + 1.18,  0.40, None),  # 5 stator R bottom
            (cx + 1.18,  0.54, None),  # 6 guidance rail R
            (cx + 1.06,  0.62, None),  # 7 top deck R
            (cx - 1.06,  0.62, None),  # 8 top deck L
            (cx - 1.18,  0.54, None),  # 9 guidance rail L
            (cx - 1.18,  0.40, None),  # 10 stator L bottom
            (cx - 0.85,  0.34, None),  # 11 neck L
            (cx - 0.92, -0.02, None),  # 12 plinth L
            (cx - 1.65, -0.02, None),  # 13 slab L rim
        ]
        g_faces = {
            0: (100, 105, 112, 255),
            1: (136, 142, 150, 255),
            2: (184, 190, 198, 255),
            3: (152, 158, 166, 255),
            4: (78, 86, 98, 255),     # dark stator under-pack
            5: (126, 146, 166, 255),  # galvanized steel guidance rail R
            6: (176, 192, 208, 255),  # top bevel R
            7: (224, 232, 240, 255),  # bright top deck
            8: (190, 204, 218, 255),  # top bevel L
            9: (108, 126, 144, 255),  # guidance rail L
            10: (72, 80, 92, 255),    # stator under L
            11: (132, 138, 146, 255),
            12: (178, 184, 192, 255),
            13: (116, 122, 130, 255),
        }
        _draw_extruded_profile(
            canvas,
            g_pts,
            y_front,
            y_back,
            g_faces,
            front_color=(168, 175, 184, 255),
        )

        # Steel functional sliding edge strips on top deck
        for sx in (-0.88, 0.88):
            strip = [
                _proj(cx + sx - 0.14, y_back, 0.628),
                _proj(cx + sx + 0.14, y_back, 0.628),
                _proj(cx + sx + 0.14, y_front, 0.628),
                _proj(cx + sx - 0.14, y_front, 0.628),
            ]
            _fill_poly(canvas, strip, (132, 156, 178, 255))

        # SMT turquoise-cyan + orange side livery stripe on outer concrete viaduct/plinth
        if cx > 0:
            cyan_band = [
                _proj(cx + 0.90, y_back, 0.18),
                _proj(cx + 0.88, y_back, 0.27),
                _proj(cx + 0.88, y_front, 0.27),
                _proj(cx + 0.90, y_front, 0.18),
            ]
            _fill_poly(canvas, cyan_band, (0, 168, 212, 255))
            orange_band = [
                _proj(cx + 0.91, y_back, 0.11),
                _proj(cx + 0.90, y_back, 0.17),
                _proj(cx + 0.90, y_front, 0.17),
                _proj(cx + 0.91, y_front, 0.11),
            ]
            _fill_poly(canvas, orange_band, (240, 128, 24, 255))

    # 5. Crisp bottom-right SMT color pill badge so icon is unmistakably Maglev in UI
    badge_bg = [(352.0, 392.0), (476.0, 392.0), (476.0, 464.0), (352.0, 464.0)]
    _fill_poly(canvas, badge_bg, (22, 34, 48, 235))
    badge_cyan = [(364.0, 404.0), (464.0, 404.0), (464.0, 428.0), (364.0, 428.0)]
    _fill_poly(canvas, badge_cyan, (0, 174, 218, 255))
    badge_orange = [(364.0, 434.0), (464.0, 434.0), (464.0, 452.0), (364.0, 452.0)]
    _fill_poly(canvas, badge_orange, (242, 132, 24, 255))

    # 2x2 box filter downsample -> crisp 256x256 8-bit RGBA
    down = canvas.astype(np.float32).reshape(256, 2, 256, 2, 4).mean(axis=(1, 3))
    out_u8 = np.clip(np.rint(down), 0, 255).astype(np.uint8)

    out_path = os.path.join(train_specs.PROJECT_ROOT, "thumbnail", "SMT_Track_Icon.png")
    write_png_rgba8(out_path, out_u8)
    print(f"Wrote {out_path} (256x256, 8-bit RGBA)")
    return out_path


if __name__ == "__main__":
    generate_track_icon()
