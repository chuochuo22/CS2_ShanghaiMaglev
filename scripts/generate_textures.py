"""Generate CS2-compliant 2048x2048 8-bit RGBA PBR textures for SMT_EndCar and SMT_MidCar."""

from __future__ import annotations

import math
import os
import struct
import sys
import zlib
from typing import Dict, List, Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_specs as specs

TEX_SIZE = 2048

# ---------------------------------------------------------------------------
# Pure NumPy + zlib 8-bit RGBA PNG writer (zero gamma distortion)
# ---------------------------------------------------------------------------

def write_png_rgba8(filepath: str, rgba: np.ndarray) -> None:
    """Write (H, W, 4) uint8 numpy array to an 8-bit RGBA PNG file."""
    assert rgba.dtype == np.uint8 and rgba.ndim == 3 and rgba.shape[2] == 4
    h, w, _ = rgba.shape
    os.makedirs(os.path.dirname(filepath), exist_ok=True)

    # Prepend filter byte 0 (None) to each scanline
    raw = np.zeros((h, w * 4 + 1), dtype=np.uint8)
    raw[:, 1:] = rgba.reshape(h, w * 4)
    compressed = zlib.compress(raw.tobytes(), level=9)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)  # 8-bit, RGBA (color type 6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )
    with open(filepath, "wb") as f:
        f.write(png_bytes)


# ---------------------------------------------------------------------------
# Minimal crisp bitmap/vector-glyph font for SMT & Shanghai Transrapid
# ---------------------------------------------------------------------------

# 5x7 uppercase + lowercase + space glyphs (rows top-to-bottom, 5 bits per row)
GLYPHS_5X7: Dict[str, List[str]] = {
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "h": ["10000", "10000", "10110", "11001", "10001", "10001", "10001"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "n": ["00000", "00000", "10110", "11001", "10001", "10001", "10001"],
    "g": ["00000", "00000", "01111", "10001", "01111", "00001", "01110"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    "r": ["00000", "00000", "10110", "11001", "10000", "10000", "10000"],
    "p": ["00000", "00000", "11110", "10001", "11110", "10000", "10000"],
    "d": ["00001", "00001", "01101", "10011", "10001", "10001", "01111"],
    "s": ["00000", "00000", "01111", "10000", "01110", "00001", "11110"],
}


def render_text_mask(text: str, out_h: int, out_w: int, bold: bool = False) -> np.ndarray:
    """Render smooth antialiased text mask of exact shape (out_h, out_w) using bilinear supersampling."""
    char_w = 5
    char_h = 7
    gap = 1
    total_cols = len(text) * (char_w + gap) - gap
    grid = np.zeros((char_h, max(1, total_cols)), dtype=np.float32)
    for idx, ch in enumerate(text):
        g = GLYPHS_5X7.get(ch, GLYPHS_5X7[" "])
        col0 = idx * (char_w + gap)
        for r in range(char_h):
            for c in range(char_w):
                if g[r][c] == "1":
                    grid[r, col0 + c] = 1.0
                    if bold and col0 + c + 1 < total_cols:
                        grid[r, col0 + c + 1] = 1.0

    # Pad 1px border so edges stay crisp
    grid = np.pad(grid, 1, mode="constant", constant_values=0.0)
    gh, gw = grid.shape

    # Bilinear interpolation onto target (out_h, out_w)
    ys = np.linspace(0.5, gh - 1.5, out_h)
    xs = np.linspace(0.5, gw - 1.5, out_w)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    wy = (ys - y0)[:, None]
    wx = (xs - x0)[None, :]
    y1 = np.minimum(y0 + 1, gh - 1)
    x1 = np.minimum(x0 + 1, gw - 1)

    val = (
        grid[np.ix_(y0, x0)] * (1.0 - wy) * (1.0 - wx)
        + grid[np.ix_(y0, x1)] * (1.0 - wy) * wx
        + grid[np.ix_(y1, x0)] * wy * (1.0 - wx)
        + grid[np.ix_(y1, x1)] * wy * wx
    )
    # Sharpen slightly via smoothstep for crisp anti-aliased edges
    return np.clip((val - 0.32) / 0.36, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Texture Layer Buffers
# ---------------------------------------------------------------------------

class TextureSet:
    """Holds float32 [0,1] working buffers for all 5 CS2 texture maps."""

    def __init__(self, size: int = TEX_SIZE):
        self.size = size
        self.base = np.zeros((size, size, 4), dtype=np.float32)
        self.base[..., :3] = 0.94
        self.base[..., 3] = 1.0

        # MaskMap: R=Metallic, G=Coat, B=0(strict!), A=Glossiness
        self.mask = np.zeros((size, size, 4), dtype=np.float32)
        self.mask[..., 0] = 0.04  # metallic (satin painted aluminum)
        self.mask[..., 1] = 0.25  # coat
        self.mask[..., 2] = 0.00  # unused, must be 0
        self.mask[..., 3] = 0.58  # glossiness

        # Heightmap for Sobel Normal generation (0.5 neutral)
        self.height = np.full((size, size), 0.5, dtype=np.float32)

        # ControlMask: RGB=0 (no tint overwrite), A=SnowRemove (1=no snow, 0=snow)
        self.control = np.zeros((size, size, 4), dtype=np.float32)
        self.control[..., 3] = 1.0  # default remove snow on vertical faces

        # Emissive: RGB self-illumination, A=1
        self.emissive = np.zeros((size, size, 4), dtype=np.float32)
        self.emissive[..., 3] = 1.0

    def apply_patch(
        self,
        rect: specs.UVRect,
        patch_base: np.ndarray,
        patch_mask: np.ndarray,
        patch_height: np.ndarray,
        patch_snow_remove: np.ndarray,
        patch_emissive: np.ndarray,
    ) -> None:
        """Blit a (ph, pw) patch mapped to UVRect into the 2048x2048 buffers."""
        s = self.size
        x0 = max(0, int(round(rect.u0 * s)))
        x1 = min(s, int(round(rect.u1 * s)))
        y0 = max(0, int(round((1.0 - rect.v1) * s)))
        y1 = min(s, int(round((1.0 - rect.v0) * s)))
        ph, pw = patch_base.shape[:2]
        assert ph == (y1 - y0) and pw == (x1 - x0), f"Patch {(ph, pw)} != rect {(y1-y0, x1-x0)}"

        self.base[y0:y1, x0:x1, :3] = patch_base
        self.mask[y0:y1, x0:x1, :] = patch_mask
        self.height[y0:y1, x0:x1] = patch_height
        self.control[y0:y1, x0:x1, 3] = patch_snow_remove
        self.emissive[y0:y1, x0:x1, :3] = patch_emissive

        # 8-px UV island dilation/edge-padding to prevent mipmap gutter bleeding across mirrored/adjacent seams
        pad = 8
        py0, py1 = max(0, y0 - pad), min(s, y1 + pad)
        px0, px1 = max(0, x0 - pad), min(s, x1 + pad)
        for buf in (
            self.base[..., :3],
            self.mask,
            self.height,
            self.control[..., 3],
            self.emissive[..., :3],
        ):
            if px0 < x0:
                buf[y0:y1, px0:x0] = buf[y0:y1, x0 : x0 + 1]
            if x1 < px1:
                buf[y0:y1, x1:px1] = buf[y0:y1, x1 - 1 : x1]
            if py0 < y0:
                buf[py0:y0, px0:px1] = buf[y0 : y0 + 1, px0:px1]
            if y1 < py1:
                buf[y1:py1, px0:px1] = buf[y1 - 1 : y1, px0:px1]

    def export(self, out_dir: str, prefix: str) -> None:
        os.makedirs(out_dir, exist_ok=True)

        def to_u8(arr: np.ndarray) -> np.ndarray:
            return np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)

        # Strict enforcement of MaskMap Blue = 0
        self.mask[..., 2] = 0.0

        # Compute OpenGL tangent-space Normal map from heightmap
        # Sobel gradients
        h = self.height
        hp = np.pad(h, 1, mode="edge")
        gx = (
            (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
        ) * 0.25
        gy = (
            (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
        ) * 0.25

        # OpenGL normal: +X right, +Y up (note image row increases downward, so dy inverted)
        strength = 3.2
        nx = -gx * strength
        ny = gy * strength
        nz = np.ones_like(nx)
        inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        normal_rgba = np.zeros((self.size, self.size, 4), dtype=np.float32)
        normal_rgba[..., 0] = (nx * inv_len) * 0.5 + 0.5
        normal_rgba[..., 1] = (ny * inv_len) * 0.5 + 0.5
        normal_rgba[..., 2] = (nz * inv_len) * 0.5 + 0.5
        normal_rgba[..., 3] = 1.0

        write_png_rgba8(os.path.join(out_dir, f"{prefix}_BaseColor.png"), to_u8(self.base))
        write_png_rgba8(os.path.join(out_dir, f"{prefix}_MaskMap.png"), to_u8(self.mask))
        write_png_rgba8(os.path.join(out_dir, f"{prefix}_Normal.png"), to_u8(normal_rgba))
        write_png_rgba8(os.path.join(out_dir, f"{prefix}_ControlMask.png"), to_u8(self.control))
        write_png_rgba8(os.path.join(out_dir, f"{prefix}_Emissive.png"), to_u8(self.emissive))


# ---------------------------------------------------------------------------
# Antialiased Drawing Primitives on Patch Grid
# ---------------------------------------------------------------------------

def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def rounded_rect_sdf(px: np.ndarray, py: np.ndarray, x0: float, y0: float, x1: float, y1: float, r: float) -> np.ndarray:
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    hx = 0.5 * (x1 - x0) - r
    hy = 0.5 * (y1 - y0) - r
    dx = np.maximum(np.abs(px - cx) - hx, 0.0)
    dy = np.maximum(np.abs(py - cy) - hy, 0.0)
    return np.sqrt(dx * dx + dy * dy) - r


def blit_smt_logo(
    rgb: np.ndarray,
    mask: np.ndarray,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    cx: float,
    cy: float,
    width_m: float,
    height_m: float,
    color: Tuple[float, float, float],
    text_color: Tuple[float, float, float] | None = None,
) -> None:
    """Draw curved maglev swoosh + 'SMT' letters centered at (cx, cy)."""
    if text_color is None:
        text_color = color
    # Curved aerodynamic swoosh above text
    nx = (x_grid - cx) / max(1e-5, width_m * 0.5)
    ny = (y_grid - (cy + height_m * 0.20)) / max(1e-5, height_m * 0.35)
    # Arch curve: ny_curve = 0.35 * (1 - nx^2)
    curve_dist = np.abs(ny - 0.35 * (1.0 - nx * nx))
    swoosh = (
        (np.abs(nx) <= 1.0)
        * np.clip(1.0 - smoothstep(0.10, 0.22, curve_dist), 0.0, 1.0)
        * np.clip(1.0 - smoothstep(0.85, 1.02, np.abs(nx)), 0.0, 1.0)
    )
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - swoosh) + color[c] * swoosh

    # Render 'SMT' letters cleanly into a mask and stamp into pixel bounding box
    # Find pixel bounding box of text area
    tx0 = cx - width_m * 0.42
    tx1 = cx + width_m * 0.42
    ty0 = cy - height_m * 0.44
    ty1 = cy + height_m * 0.08
    in_box = (x_grid >= tx0) & (x_grid <= tx1) & (y_grid >= ty0) & (y_grid <= ty1)
    rows, cols = np.where(in_box)
    if rows.size == 0:
        return
    r0, r1 = rows.min(), rows.max() + 1
    c0, c1 = cols.min(), cols.max() + 1
    ph_box = max(7, r1 - r0)
    pw_box = max(17, c1 - c0)
    tm_fit = render_text_mask("SMT", out_h=ph_box, out_w=pw_box, bold=True)
    for c in range(3):
        rgb[r0:r1, c0:c1, c] = rgb[r0:r1, c0:c1, c] * (1.0 - tm_fit) + text_color[c] * tm_fit
    mask[r0:r1, c0:c1, 3] = np.maximum(mask[r0:r1, c0:c1, 3], tm_fit * 0.60)


def stamp_text(
    rgb: np.ndarray,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    text: str,
    color: Tuple[float, float, float],
    bold: bool = False,
) -> None:
    in_box = (x_grid >= x0) & (x_grid <= x1) & (y_grid >= y0) & (y_grid <= y1)
    rows, cols = np.where(in_box)
    if rows.size == 0:
        return
    r0, r1 = rows.min(), rows.max() + 1
    c0, c1 = cols.min(), cols.max() + 1
    ph_box = max(7, r1 - r0)
    pw_box = max(6 * len(text), c1 - c0)
    tm_fit = render_text_mask(text, out_h=ph_box, out_w=pw_box, bold=bold)
    for c in range(3):
        rgb[r0:r1, c0:c1, c] = rgb[r0:r1, c0:c1, c] * (1.0 - tm_fit) + color[c] * tm_fit


# ---------------------------------------------------------------------------
# Side Patch Generator (Shared Logic for Left/Right and End/Mid Cars)
# ---------------------------------------------------------------------------

def build_side_patch(
    rect: specs.UVRect,
    car_len: float,
    is_end_car: bool,
    is_right_side: bool,
    features: List[Tuple[float, float, str]],
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Build (base_rgb, mask_rgba, height, snow_remove, emissive_rgb) for one car side.
    """
    s = TEX_SIZE
    x0 = max(0, int(round(rect.u0 * s)))
    x1 = min(s, int(round(rect.u1 * s)))
    y0 = max(0, int(round((1.0 - rect.v1) * s)))
    y1 = min(s, int(round((1.0 - rect.v0) * s)))
    pw = x1 - x0
    ph = y1 - y0
    half_len = car_len * 0.5

    # Coordinate grids in meters:
    # u_frac in [0, 1] left-to-right across patch
    u_frac = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    # t_frac in [0, 1] bottom-to-top (row 0 is top -> t=1, row ph-1 is bottom -> t=0)
    t_frac = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph

    # Map t_frac -> physical reference Z (constant-section Z before nose taper)
    side_pts = specs.RIGHT_HALF_PROFILE[specs.SIDE_START_IDX : specs.SIDE_END_IDX + 1]
    z_vals = np.array([p[1] for p in side_pts], dtype=np.float32)
    arc_vals = np.array(specs.SIDE_ARC_FRACS, dtype=np.float32)
    z_ref_1d = np.interp(t_frac, arc_vals, z_vals)

    # Map u_frac -> car longitudinal Y (-half_len = nose/front, +half_len = rear)
    # Left side (-X): viewer screen left is +half_len (rear), screen right is -half_len (nose)
    # Right side (+X): viewer screen left is -half_len (nose), screen right is +half_len (rear)
    if is_right_side:
        y_car_1d = -half_len + u_frac * car_len
    else:
        y_car_1d = half_len - u_frac * car_len
    x_read_1d = -half_len + u_frac * car_len  # always increases screen left->right

    # 2D broadcast grids
    y_car = np.broadcast_to(y_car_1d[None, :], (ph, pw))
    x_read = np.broadcast_to(x_read_1d[None, :], (ph, pw))
    z_ref = np.broadcast_to(z_ref_1d[:, None], (ph, pw))

    # Color palette (linear/sRGB clean tones)
    c_white = np.array([0.945, 0.953, 0.968], dtype=np.float32)
    c_lower_white = np.array([0.915, 0.925, 0.940], dtype=np.float32)
    c_skirt = np.array([0.220, 0.243, 0.275], dtype=np.float32)
    c_teal = np.array([0.000, 0.545, 0.620], dtype=np.float32)
    c_orange = np.array([0.910, 0.415, 0.110], dtype=np.float32)
    c_navy = np.array([0.086, 0.133, 0.188], dtype=np.float32)
    c_winband = np.array([0.075, 0.090, 0.115], dtype=np.float32)
    c_glass = np.array([0.105, 0.145, 0.195], dtype=np.float32)
    c_gangway = np.array([0.110, 0.122, 0.140], dtype=np.float32)
    c_vent = np.array([0.140, 0.160, 0.190], dtype=np.float32)

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    rgb[...] = c_white

    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.04  # painted aluminum
    mask[..., 1] = 0.25  # subtle clearcoat
    mask[..., 2] = 0.00  # B strictly 0
    mask[..., 3] = 0.58  # satin-gloss rail paint

    height = np.full((ph, pw), 0.52, dtype=np.float32)
    snow_remove = np.ones((ph, pw), dtype=np.float32)  # 1 = block snow on sides
    emissive = np.zeros((ph, pw, 3), dtype=np.float32)

    # 1. Wrap-around dark charcoal skirt boundary
    # On EndCar forward nose (y <= -8.65), lower skirt boundary smoothly drops to bumper apron bottom (0.62 m)
    if is_end_car:
        drop_t = smoothstep(-8.65, -11.35, y_car)
        skirt_top_eff = specs.Z_SKIRT_TOP * (1.0 - drop_t) + 0.62 * drop_t
    else:
        skirt_top_eff = specs.Z_SKIRT_TOP

    # 2. Livery stripes: on EndCar forward of door (-8.65), curve downward parallel to cab window bottom arch
    # and plunge straight into the lower skirt/ground edge without bending horizontal or extending onto the front nose
    z_cab_end = 1.320
    span_bot_cab = 1.85  # -8.65 -> -10.50 (lengthened horizontal end line L_end = 1.85 m)
    sin_b_cab, cos_b_cab = math.sin(math.radians(60.0)), math.cos(math.radians(60.0))
    if is_end_car:
        fb_raw_s = np.maximum(0.0, (-8.65 - y_car) / span_bot_cab)
        fb_c_s = np.minimum(1.0, fb_raw_s)
        eb_arc_s = (1.0 - np.sqrt(np.maximum(0.0, 1.0 - (fb_c_s * sin_b_cab) ** 2))) / (1.0 - cos_b_cab)
        eb_ext_s = eb_arc_s + np.maximum(0.0, fb_raw_s - 1.0) * (1.0 + 1.0 / cos_b_cab)
        stripe_drop = (specs.Z_WINBAND_BOT - z_cab_end) * eb_ext_s
        teal_bot = specs.Z_TEAL_BOT - stripe_drop
        teal_top = specs.Z_TEAL_TOP - stripe_drop
        orange_bot = specs.Z_ORANGE_BOT - stripe_drop
        orange_top = specs.Z_ORANGE_TOP - stripe_drop
        pin_bot = specs.Z_PINSTRIPE_BOT - stripe_drop
        pin_top = specs.Z_PINSTRIPE_TOP - stripe_drop
    else:
        teal_bot, teal_top = specs.Z_TEAL_BOT, specs.Z_TEAL_TOP
        orange_bot, orange_top = specs.Z_ORANGE_BOT, specs.Z_ORANGE_TOP
        pin_bot, pin_top = specs.Z_PINSTRIPE_BOT, specs.Z_PINSTRIPE_TOP

    # Lower white body tint (below pinstripe -> skirt top; follows diving pinstripe on EndCar nose)
    in_lower = (z_ref >= skirt_top_eff) & (z_ref < pin_bot)
    rgb[in_lower] = c_lower_white

    # Paint dark charcoal skirt
    skirt_blend = smoothstep(skirt_top_eff + 0.015, skirt_top_eff - 0.015, z_ref)
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - skirt_blend) + c_skirt[c] * skirt_blend
    in_skirt = z_ref < skirt_top_eff
    mask[in_skirt, 0] = 0.12
    mask[in_skirt, 1] = 0.00
    mask[in_skirt, 3] = 0.25
    height[in_skirt] = 0.48

    # Skirt horizontal crease & vertical panel seams every ~2.0 m
    crease = np.exp(-((z_ref - skirt_top_eff) / 0.008) ** 2)
    height -= 0.16 * crease
    for seam_y in np.arange(-half_len + 1.0, half_len - 0.5, 2.04):
        if is_end_car and seam_y < -9.2:
            continue
        seam = np.exp(-((y_car - seam_y) / 0.009) ** 2) * in_skirt
        height -= 0.14 * seam
        for c in range(3):
            rgb[..., c] *= (1.0 - 0.18 * seam)

    # 3. Paint livery stripes (clipped cleanly above skirt so diving nose stripes terminate cleanly at the bottom edge)
    above_skirt = 1.0 - skirt_blend

    def paint_band(z_lo, z_hi, col: np.ndarray, edge: float = 0.008) -> None:
        m = (
            smoothstep(z_lo - edge, z_lo + edge, z_ref)
            * smoothstep(z_hi + edge, z_hi - edge, z_ref)
            * above_skirt
        )
        for c in range(3):
            rgb[..., c] = rgb[..., c] * (1.0 - m) + col[c] * m

    paint_band(pin_bot, pin_top, c_navy, 0.006)
    paint_band(orange_bot, orange_top, c_orange, 0.008)
    paint_band(teal_bot, teal_top, c_teal, 0.008)

    # 4. Continuous black window band (starts right at front door -8.65, sweeping forward along quarter-ellipse nose)
    body_end_limit = half_len - specs.GANGWAY_DEPTH
    winband_y_ok = (y_car >= (-8.65 if is_end_car else -body_end_limit + 0.12)) & (y_car <= body_end_limit - 0.12)
    wb_mask = (
        smoothstep(specs.Z_WINBAND_BOT - 0.008, specs.Z_WINBAND_BOT + 0.008, z_ref)
        * smoothstep(specs.Z_WINBAND_TOP + 0.008, specs.Z_WINBAND_TOP - 0.008, z_ref)
        * winband_y_ok
    )
    if is_end_car:
        # Outward-convex partial-ellipse top & bottom arches (horizontal tangent at -8.65, zero S-bend)
        # joined by a straight horizontal end line at z_end=1.320 (L_end=1.850 m > L_start=1.015 m)
        span_top = 3.70  # -8.65 -> -12.35 (unchanged)
        sin_t, cos_t = math.sin(math.radians(66.0)), math.cos(math.radians(66.0))

        ft_raw = np.maximum(0.0, (-8.65 - y_car) / span_top)
        ft_c = np.minimum(1.0, ft_raw)
        et_arc = (1.0 - np.sqrt(np.maximum(0.0, 1.0 - (ft_c * sin_t) ** 2))) / (1.0 - cos_t)
        et = et_arc + np.maximum(0.0, ft_raw - 1.0) * (1.0 + 1.0 / cos_t)
        z_cab_top = specs.Z_WINBAND_TOP - (specs.Z_WINBAND_TOP - z_cab_end) * et

        fb_c = np.clip((-8.65 - y_car) / span_bot_cab, 0.0, 1.0)
        eb = (1.0 - np.sqrt(np.maximum(0.0, 1.0 - (fb_c * sin_b_cab) ** 2))) / (1.0 - cos_b_cab)
        z_cab_bot = specs.Z_WINBAND_BOT - (specs.Z_WINBAND_BOT - z_cab_end) * eb

        in_cab_box = (y_car >= -12.40) & (y_car < -8.64)
        cab_mask = (
            smoothstep(z_cab_bot - 0.008, z_cab_bot + 0.008, z_ref)
            * smoothstep(z_cab_top + 0.010, z_cab_top - 0.010, z_ref)
            * in_cab_box
        )
        wb_mask = np.maximum(wb_mask, cab_mask)

    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - wb_mask) + c_winband[c] * wb_mask
    wb_bool = wb_mask > 0.5
    mask[wb_bool, 0] = 0.02
    mask[wb_bool, 1] = 0.50
    mask[wb_bool, 3] = 0.78
    height[wb_bool] = 0.44

    # 5. Passenger windows, cab glass, inline louver bay, and white sliding plug doors
    for fy0, fy1, kind in features:
        if kind == "window":
            sdf = rounded_rect_sdf(y_car, z_ref, fy0, specs.Z_WIN_GLASS_BOT, fy1, specs.Z_WIN_GLASS_TOP, 0.06)
            gm = 1.0 - smoothstep(-0.010, 0.010, sdf)
            # Subtle vertical sky reflection tint inside window
            v_grad = np.clip((z_ref - specs.Z_WIN_GLASS_BOT) / (specs.Z_WIN_GLASS_TOP - specs.Z_WIN_GLASS_BOT), 0.0, 1.0)
            for c in range(3):
                glass_col = c_glass[c] + 0.055 * (v_grad ** 1.8)
                rgb[..., c] = rgb[..., c] * (1.0 - gm) + glass_col * gm
            g_bool = gm > 0.5
            mask[g_bool, 0] = 0.02
            mask[g_bool, 1] = 0.65
            mask[g_bool, 3] = 0.90
            height[g_bool] = 0.40
            # Subtle warm cabin interior glow (kept <= 0.22 to prevent HDRP daytime/nighttime blowout)
            glow_profile = 0.40 + 0.60 * np.sin(np.pi * v_grad)
            em_m = gm * glow_profile
            emissive[..., 0] = np.maximum(emissive[..., 0], 0.22 * em_m)
            emissive[..., 1] = np.maximum(emissive[..., 1], 0.18 * em_m)
            emissive[..., 2] = np.maximum(emissive[..., 2], 0.11 * em_m)

        elif kind == "cab_window":
            # Unified deep dark glazed side cab band flush inside outward-convex arches & horizontal end line
            z_g_end = 1.340
            span_top = 3.70
            sin_t, cos_t = math.sin(math.radians(66.0)), math.cos(math.radians(66.0))

            ft_raw = np.maximum(0.0, (-8.65 - y_car) / span_top)
            ft_c = np.minimum(1.0, ft_raw)
            et_arc = (1.0 - np.sqrt(np.maximum(0.0, 1.0 - (ft_c * sin_t) ** 2))) / (1.0 - cos_t)
            et = et_arc + np.maximum(0.0, ft_raw - 1.0) * (1.0 + 1.0 / cos_t)
            z_g_top = (specs.Z_WINBAND_TOP - 0.025) - ((specs.Z_WINBAND_TOP - 0.025) - z_g_end) * et

            fb_c = np.clip((-8.65 - y_car) / span_bot_cab, 0.0, 1.0)
            eb = (1.0 - np.sqrt(np.maximum(0.0, 1.0 - (fb_c * sin_b_cab) ** 2))) / (1.0 - cos_b_cab)
            z_g_bot = (specs.Z_WINBAND_BOT + 0.025) - ((specs.Z_WINBAND_BOT + 0.025) - z_g_end) * eb

            gm = (
                smoothstep(z_g_bot - 0.008, z_g_bot + 0.008, z_ref)
                * smoothstep(z_g_top + 0.010, z_g_top - 0.010, z_ref)
                * smoothstep(-8.67, -8.72, y_car)
                * (y_car >= -12.36)
                * (y_car <= -8.65)
            )
            v_grad = np.clip((z_ref - z_g_bot) / np.maximum(0.15, z_g_top - z_g_bot), 0.0, 1.0)
            for c in range(3):
                glazed_col = c_winband[c] + 0.018 * (v_grad ** 1.8)
                rgb[..., c] = rgb[..., c] * (1.0 - gm) + glazed_col * gm
            g_bool = gm > 0.5
            mask[g_bool, 0] = 0.02
            mask[g_bool, 1] = 0.65
            mask[g_bool, 3] = 0.90
            height[g_bool] = 0.43

        elif kind == "louver":
            # Solid black equipment louver bay with tall vertical dark vent slit & horizontal slats
            sdf = rounded_rect_sdf(y_car, z_ref, fy0, specs.Z_WIN_GLASS_BOT - 0.02, fy1, specs.Z_WIN_GLASS_TOP + 0.02, 0.04)
            lm = 1.0 - smoothstep(-0.010, 0.010, sdf)
            slats = 0.5 + 0.5 * np.sin((z_ref - specs.Z_WIN_GLASS_BOT) * 140.0)
            # Vertical center vent divider slit
            yc = 0.5 * (fy0 + fy1)
            slit = np.exp(-((y_car - yc) / 0.035) ** 2) * (lm > 0.5)
            for c in range(3):
                col = 0.055 + 0.030 * slats - 0.025 * slit
                rgb[..., c] = rgb[..., c] * (1.0 - lm) + col * lm
            l_bool = lm > 0.5
            mask[l_bool, 0] = 0.18
            mask[l_bool, 1] = 0.05
            mask[l_bool, 3] = 0.35
            louver_h = 0.42 + 0.03 * slats - 0.08 * slit
            height[l_bool] = louver_h[l_bool]

        elif kind == "door":
            # White sliding plug door interrupting the black window band, stripes continue unbroken on lower half!
            # Restore pearl white on the upper half of the door leaf (Z >= Z_WINBAND_BOT - 0.02)
            sdf_door = rounded_rect_sdf(y_car, z_ref, fy0, specs.Z_DOOR_BOT, fy1, specs.Z_DOOR_TOP, 0.04)
            door_area = 1.0 - smoothstep(-0.010, 0.010, sdf_door)
            upper_door = door_area * smoothstep(specs.Z_TEAL_TOP + 0.02, specs.Z_TEAL_TOP + 0.06, z_ref)
            for c in range(3):
                rgb[..., c] = rgb[..., c] * (1.0 - upper_door) + c_white[c] * upper_door
            ud_bool = upper_door > 0.5
            mask[ud_bool, 0] = 0.04
            mask[ud_bool, 1] = 0.25
            mask[ud_bool, 3] = 0.58
            height[ud_bool] = 0.54  # plug door sits slightly proud

            # Door perimeter recessed seam
            seam_sdf = np.abs(sdf_door)
            door_seam = (1.0 - smoothstep(0.008, 0.022, seam_sdf)) * (z_ref >= specs.Z_DOOR_BOT - 0.02)
            height -= 0.16 * door_seam
            for c in range(3):
                rgb[..., c] *= (1.0 - 0.45 * door_seam)

            # Tall vertical oval / pill door window in black rubber gasket
            yc = 0.5 * (fy0 + fy1)
            sdf_gasket = rounded_rect_sdf(y_car, z_ref, yc - 0.22, specs.Z_DOOR_GLASS_BOT - 0.04, yc + 0.22, specs.Z_DOOR_GLASS_TOP + 0.04, 0.20)
            gasket_m = 1.0 - smoothstep(-0.008, 0.008, sdf_gasket)
            sdf_pill = rounded_rect_sdf(y_car, z_ref, yc - 0.17, specs.Z_DOOR_GLASS_BOT, yc + 0.17, specs.Z_DOOR_GLASS_TOP, 0.165)
            pill_m = 1.0 - smoothstep(-0.008, 0.008, sdf_pill)

            for c in range(3):
                rgb[..., c] = rgb[..., c] * (1.0 - gasket_m) + 0.06 * gasket_m
                rgb[..., c] = rgb[..., c] * (1.0 - pill_m) + c_glass[c] * pill_m
            p_bool = pill_m > 0.5
            mask[p_bool, 0] = 0.03
            mask[p_bool, 1] = 0.96
            mask[p_bool, 3] = 0.96
            height[p_bool] = 0.42
            em_d = pill_m * 0.72
            emissive[..., 0] = np.maximum(emissive[..., 0], 0.22 * em_d)
            emissive[..., 1] = np.maximum(emissive[..., 1], 0.18 * em_d)
            emissive[..., 2] = np.maximum(emissive[..., 2], 0.11 * em_d)

            # Door vertical recessed grab handle + button panel
            handle_m = 1.0 - smoothstep(-0.006, 0.006, rounded_rect_sdf(y_car, z_ref, fy1 - 0.20, 1.30, fy1 - 0.14, 1.56, 0.02))
            btn_m = 1.0 - smoothstep(-0.005, 0.005, rounded_rect_sdf(y_car, z_ref, fy1 + 0.06, 1.24, fy1 + 0.14, 1.38, 0.015))
            for c in range(3):
                rgb[..., c] = rgb[..., c] * (1.0 - handle_m) + 0.25 * handle_m
                rgb[..., c] = rgb[..., c] * (1.0 - btn_m) + 0.12 * btn_m
            height -= 0.08 * handle_m
            mask[handle_m > 0.5, 0] = 0.75

    # 6. Lower-body cooling grilles (small recessed dark perforated grilles below pinstripe, avoiding doors)
    door_intervals = [(fy0 - 0.2, fy1 + 0.2) for fy0, fy1, kind in features if kind == "door"]
    grille_ys = np.arange(-6.0 if is_end_car else -9.6, 10.5 if is_end_car else 9.8, 3.6)
    for gy in grille_ys:
        if any(d0 <= gy <= d1 for d0, d1 in door_intervals):
            continue
        sdf_v = rounded_rect_sdf(y_car, z_ref, gy - 0.36, specs.Z_COOLING_VENT_BOT, gy + 0.36, specs.Z_COOLING_VENT_TOP, 0.02)
        vm = 1.0 - smoothstep(-0.008, 0.008, sdf_v)
        louver_bars = 0.5 + 0.5 * np.sin(z_ref * 170.0)
        for c in range(3):
            rgb[..., c] = rgb[..., c] * (1.0 - vm) + (c_vent[c] + 0.06 * louver_bars) * vm
        v_bool = vm > 0.5
        mask[v_bool, 0] = 0.55
        mask[v_bool, 1] = 0.15
        mask[v_bool, 3] = 0.40
        vent_h = 0.41 + 0.03 * louver_bars
        height[v_bool] = vent_h[v_bool]

    # 7. Subtle dark weatherstrip gasket edge at recessed coupling end (body_end_limit)
    end_edge = half_len - specs.GANGWAY_DEPTH
    if is_end_car:
        gw = smoothstep(end_edge - 0.05, end_edge - 0.01, y_car)
    else:
        gw = smoothstep(end_edge - 0.05, end_edge - 0.01, np.abs(y_car))

    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - gw) + c_gangway[c] * gw
    gw_bool = gw > 0.5
    mask[gw_bool, 0] = 0.02
    mask[gw_bool, 1] = 0.00
    mask[gw_bool, 3] = 0.16
    height[gw_bool] = 0.46

    return rgb, mask, height, snow_remove, emissive


# ---------------------------------------------------------------------------
# Roof, Front Nose, and Gangway/Underside Patch Generators
# ---------------------------------------------------------------------------

def build_roof_patch(rect: specs.UVRect, car_len: float, is_end_car: bool) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    s = TEX_SIZE
    x0 = max(0, int(round(rect.u0 * s)))
    x1 = min(s, int(round(rect.u1 * s)))
    y0 = max(0, int(round((1.0 - rect.v1) * s)))
    y1 = min(s, int(round((1.0 - rect.v0) * s)))
    pw = x1 - x0
    ph = y1 - y0
    half_len = car_len * 0.5

    u_frac = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    t_frac = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph

    y_car_1d = -half_len + u_frac * car_len
    x_lat_1d = (t_frac - 0.5) * 2.64  # [-1.32, +1.32] m (exact 10-deg roof arc chord)
    y_car = np.broadcast_to(y_car_1d[None, :], (ph, pw))
    x_lat = np.broadcast_to(x_lat_1d[:, None], (ph, pw))

    c_white = np.array([0.945, 0.953, 0.968], dtype=np.float32)
    c_peach = np.array([0.945, 0.722, 0.588], dtype=np.float32)  # pale peach/light orange roof stripe
    c_mint = np.array([0.659, 0.847, 0.902], dtype=np.float32)   # pale blue/mint SMT roof panel
    c_gangway = np.array([0.110, 0.122, 0.140], dtype=np.float32)

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    rgb[...] = c_white
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.04
    mask[..., 1] = 0.25
    mask[..., 2] = 0.00
    mask[..., 3] = 0.56
    height = np.full((ph, pw), 0.52, dtype=np.float32)
    # Roof accumulates snow in winter -> SnowRemove = 0.0!
    snow_remove = np.zeros((ph, pw), dtype=np.float32)
    emissive = np.zeros((ph, pw, 3), dtype=np.float32)

    # Centerline pale-peach stripe
    end_edge = half_len - specs.GANGWAY_DEPTH
    y_stripe_start = -4.20 if is_end_car else -end_edge + 0.08
    y_stripe_end = end_edge - 0.08
    sdf_peach = rounded_rect_sdf(y_car, x_lat, y_stripe_start, -0.32, y_stripe_end, 0.32, 0.05)
    pm = 1.0 - smoothstep(-0.015, 0.015, sdf_peach)
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - pm) + c_peach[c] * pm

    # Subtle longitudinal panel seams on roof
    for px in (-0.95, 0.95):
        seam = np.exp(-((x_lat - px) / 0.012) ** 2)
        height -= 0.10 * seam

    if is_end_car:
        # Pale-blue/mint rectangular panel behind door-top shark-fin antenna (-7.20 to -4.80) with bold white SMT
        sdf_mint = rounded_rect_sdf(y_car, x_lat, -7.20, -0.58, -4.80, 0.58, 0.06)
        mm = 1.0 - smoothstep(-0.015, 0.015, sdf_mint)
        for c in range(3):
            rgb[..., c] = rgb[..., c] * (1.0 - mm) + c_mint[c] * mm
        blit_smt_logo(
            rgb, mask, y_car, x_lat,
            cx=-6.00, cy=0.0, width_m=1.95, height_m=0.85,
            color=(0.98, 0.99, 1.00), text_color=(0.98, 0.99, 1.00),
        )
        gw = smoothstep(end_edge - 0.05, end_edge - 0.01, y_car)
    else:
        gw = smoothstep(end_edge - 0.05, end_edge - 0.01, np.abs(y_car))

    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - gw) + c_gangway[c] * gw
    snow_remove[gw > 0.5] = 1.0
    mask[gw > 0.5, 1] = 0.0
    mask[gw > 0.5, 3] = 0.16

    return rgb, mask, height, snow_remove, emissive


def build_front_nose_patch(rect: specs.UVRect, is_end_car: bool) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    s = TEX_SIZE
    x0 = max(0, int(round(rect.u0 * s)))
    x1 = min(s, int(round(rect.u1 * s)))
    y0 = max(0, int(round((1.0 - rect.v1) * s)))
    y1 = min(s, int(round((1.0 - rect.v0) * s)))
    pw = x1 - x0
    ph = y1 - y0

    c_white = np.array([0.945, 0.953, 0.968], dtype=np.float32)
    c_gangway = np.array([0.110, 0.122, 0.140], dtype=np.float32)
    c_mask = np.array([0.110, 0.128, 0.150], dtype=np.float32)
    c_glass = np.array([0.095, 0.135, 0.185], dtype=np.float32)
    c_teal = np.array([0.000, 0.545, 0.620], dtype=np.float32)
    c_orange = np.array([0.910, 0.415, 0.110], dtype=np.float32)
    c_navy = np.array([0.086, 0.133, 0.188], dtype=np.float32)

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    rgb[...] = c_white if is_end_car else c_gangway
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.04 if is_end_car else 0.02
    mask[..., 1] = 0.25 if is_end_car else 0.00
    mask[..., 2] = 0.00
    mask[..., 3] = 0.58 if is_end_car else 0.16
    height = np.full((ph, pw), 0.52, dtype=np.float32)
    snow_remove = np.ones((ph, pw), dtype=np.float32)
    emissive = np.zeros((ph, pw, 3), dtype=np.float32)

    if not is_end_car:
        return rgb, mask, height, snow_remove, emissive

    u_frac = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    t_frac = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    wx_1d = (u_frac - 0.5) * (2.0 * specs.FRONT_PROJ_X_HALF)
    wz_1d = specs.FRONT_PROJ_Z_MIN + t_frac * (specs.FRONT_PROJ_Z_MAX - specs.FRONT_PROJ_Z_MIN)
    wx = np.broadcast_to(wx_1d[None, :], (ph, pw))
    wz = np.broadcast_to(wz_1d[:, None], (ph, pw))

    # 1. Nearly-rectangular dark charcoal windshield mask (Z in [1.32, 3.10], rounded corners under 10-deg brow)
    sdf_mask = rounded_rect_sdf(wx, wz, -1.12, 1.32, 1.12, 3.10, 0.05)
    ws_mask = 1.0 - smoothstep(-0.015, 0.015, sdf_mask)

    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - ws_mask) + c_mask[c] * ws_mask
    ws_bool = ws_mask > 0.5
    mask[ws_bool, 0] = 0.03
    mask[ws_bool, 1] = 0.50
    mask[ws_bool, 3] = 0.80
    height[ws_bool] = 0.47

    # 2. Two CLEAN RECTANGULAR split windshield glass panes (|X| in [0.16, 0.94], Z in [1.64, 2.94])
    sdf_pane = rounded_rect_sdf(np.abs(wx), wz, 0.16, 1.64, 0.94, 2.94, 0.03)
    pane_mask = 1.0 - smoothstep(-0.012, 0.012, sdf_pane)

    v_grad = np.clip((wz - 1.64) / (2.94 - 1.64), 0.0, 1.0)
    for c in range(3):
        g_col = c_glass[c] + 0.05 * (v_grad ** 1.8)
        rgb[..., c] = rgb[..., c] * (1.0 - pane_mask) + g_col * pane_mask
    p_bool = pane_mask > 0.5
    mask[p_bool, 0] = 0.02
    mask[p_bool, 1] = 0.65
    mask[p_bool, 3] = 0.90
    height[p_bool] = 0.43

    # 3. Dual circular headlight/taillight clusters inside lower portion of each rectangular pane (Z = 1.80)
    # Outer white headlights at X = +/-0.72, Z = 1.80; Inner red taillights at X = +/-0.44, Z = 1.80
    for side_sign in (-1.0, 1.0):
        # Outer white headlight
        d_hl = np.sqrt((wx - side_sign * 0.72) ** 2 + (wz - 1.80) ** 2)
        hl_bezel = 1.0 - smoothstep(0.092, 0.108, d_hl)
        hl_lens = 1.0 - smoothstep(0.070, 0.088, d_hl)
        hl_core = np.exp(-(d_hl / 0.056) ** 2)
        for c in range(3):
            rgb[..., c] = rgb[..., c] * (1.0 - hl_bezel) + 0.25 * hl_bezel
            rgb[..., c] = rgb[..., c] * (1.0 - hl_lens) + np.array([0.96, 0.97, 1.00])[c] * hl_lens
        em_hl = np.maximum(hl_lens * 0.85, hl_core)
        emissive[..., 0] = np.maximum(emissive[..., 0], 0.60 * em_hl)
        emissive[..., 1] = np.maximum(emissive[..., 1], 0.58 * em_hl)
        emissive[..., 2] = np.maximum(emissive[..., 2], 0.52 * em_hl)

        # Inner red taillight
        d_tl = np.sqrt((wx - side_sign * 0.44) ** 2 + (wz - 1.80) ** 2)
        tl_bezel = 1.0 - smoothstep(0.068, 0.082, d_tl)
        tl_lens = 1.0 - smoothstep(0.050, 0.064, d_tl)
        tl_core = np.exp(-(d_tl / 0.040) ** 2)
        for c in range(3):
            rgb[..., c] = rgb[..., c] * (1.0 - tl_bezel) + 0.20 * tl_bezel
            rgb[..., c] = rgb[..., c] * (1.0 - tl_lens) + np.array([0.78, 0.12, 0.12])[c] * tl_lens
        em_tl = np.maximum(tl_lens * 0.80, tl_core)
        emissive[..., 0] = np.maximum(emissive[..., 0], 0.62 * em_tl)
        emissive[..., 1] = np.maximum(emissive[..., 1], 0.08 * em_tl)
        emissive[..., 2] = np.maximum(emissive[..., 2], 0.06 * em_tl)

    # 4. Front lower bumper stays clean white (side stripes dive cleanly into the lower skirt/ground ahead of front door)

    # 5. Full-width horizontal bumper seam right along bottom edge of mask (Z = 1.32) + vertical coupler seams (|X| = 0.82)
    h_seam = np.exp(-((wz - 1.32) / 0.012) ** 2) * (np.abs(wx) <= 1.54)
    v_seam = np.exp(-((np.abs(wx) - 0.82) / 0.012) ** 2) * (wz >= 0.62) * (wz <= 1.32)
    door_seam = np.maximum(h_seam, v_seam)
    height -= 0.16 * door_seam
    for c in range(3):
        rgb[..., c] *= (1.0 - 0.50 * door_seam)

    # 6. Centered teal "SMT" logo on lower nose coupler hatch (X = 0, Z = 0.98)
    blit_smt_logo(
        rgb, mask, wx, wz,
        cx=0.0, cy=0.98, width_m=0.66, height_m=0.23,
        color=(0.0, 0.545, 0.620), text_color=(0.0, 0.45, 0.55),
    )

    return rgb, mask, height, snow_remove, emissive


def build_gangway_underside_patch(rect: specs.UVRect) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    s = TEX_SIZE
    x0 = max(0, int(round(rect.u0 * s)))
    x1 = min(s, int(round(rect.u1 * s)))
    y0 = max(0, int(round((1.0 - rect.v1) * s)))
    y1 = min(s, int(round((1.0 - rect.v0) * s)))
    pw = x1 - x0
    ph = y1 - y0

    u_frac = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    t_frac = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    u_grid = np.broadcast_to(u_frac[None, :], (ph, pw))
    t_grid = np.broadcast_to(t_frac[:, None], (ph, pw))

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    height = np.full((ph, pw), 0.50, dtype=np.float32)

    # Lower half (t < 0.50): solid matte dark slate charcoal for underside pocket & recessed end bulkheads
    rgb[..., 0] = 0.155
    rgb[..., 1] = 0.170
    rgb[..., 2] = 0.192
    mask[..., 0] = 0.10
    mask[..., 1] = 0.00
    mask[..., 2] = 0.00
    mask[..., 3] = 0.20

    # Upper half (t >= 0.50): pleated matte EPDM rubber accordion gangway bellows (4 vertical ribs along u)
    in_bellows = t_grid >= 0.50
    pleat = 0.5 + 0.5 * np.sin(u_grid * 4.0 * 2.0 * np.pi)
    shade = 0.085 + 0.060 * pleat
    rgb[in_bellows, 0] = shade[in_bellows] * 0.95
    rgb[in_bellows, 1] = shade[in_bellows] * 1.00
    rgb[in_bellows, 2] = shade[in_bellows] * 1.08
    mask[in_bellows, 0] = 0.02
    mask[in_bellows, 1] = 0.00
    mask[in_bellows, 3] = 0.22
    b_height = 0.36 + 0.28 * pleat
    height[in_bellows] = b_height[in_bellows]

    snow_remove = np.ones((ph, pw), dtype=np.float32)
    emissive = np.zeros((ph, pw, 3), dtype=np.float32)
    return rgb, mask, height, snow_remove, emissive


def generate_shared_textures() -> None:
    """Generate a single shared 2048x2048 8-bit PBR atlas used by both SMTEndCar and SMTMidCar."""
    print("Generating single shared 2048x2048 8-bit PBR texture set (SMTEndCar + SMTMidCar)...")
    ts = TextureSet(TEX_SIZE)

    ts.apply_patch(
        specs.UV_ATLAS["end_side"],
        *build_side_patch(specs.UV_ATLAS["end_side"], specs.END_CAR_LENGTH, True, True, specs.END_CAR_SIDE_FEATURES),
    )
    ts.apply_patch(
        specs.UV_ATLAS["mid_side"],
        *build_side_patch(specs.UV_ATLAS["mid_side"], specs.MID_CAR_LENGTH, False, True, specs.MID_CAR_SIDE_FEATURES),
    )
    ts.apply_patch(
        specs.UV_ATLAS["roof"],
        *build_roof_patch(specs.UV_ATLAS["roof"], specs.END_CAR_LENGTH, True),
    )
    ts.apply_patch(
        specs.UV_ATLAS["front_nose"],
        *build_front_nose_patch(specs.UV_ATLAS["front_nose"], True),
    )
    ts.apply_patch(
        specs.UV_ATLAS["gangway_underside"],
        *build_gangway_underside_patch(specs.UV_ATLAS["gangway_underside"]),
    )

    out_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTEndCar")
    ts.export(out_dir, "SMTEndCar")
    print(f"Exported 5 shared PNG maps -> {out_dir}")

    # Clean up any legacy duplicate MidCar PNGs so MidCar relies 100% on sharedAssets -> ../SMTEndCar/
    mid_dir = os.path.join(specs.PROJECT_ROOT, "import_ready", "SMTMidCar")
    if os.path.isdir(mid_dir):
        for fn in os.listdir(mid_dir):
            if fn.lower().endswith(".png"):
                os.remove(os.path.join(mid_dir, fn))
                print(f"Removed duplicate shared PNG -> {os.path.join(mid_dir, fn)}")


def main() -> None:
    generate_shared_textures()
    print("All shared textures generated successfully.")


if __name__ == "__main__":
    main()
