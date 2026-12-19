"""Generate a compact 1024x1024 8-bit 4-map PBR atlas with 4 vertical V-periodic columns.

CS2's SG_CurvedShader scales and wraps V (uv.y) along the track Bezier curve length,
so each material zone spans the full vertical V=[0, 1] height with exact periodicity V=0 == V=1.
"""

from __future__ import annotations

import os
import sys
from typing import Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_track_specs as tspecs
from generate_textures import smoothstep, write_png_rgba8


def _patch_dims(rect: tspecs.UVRect) -> Tuple[int, int, int, int, int, int]:
    s = tspecs.TRACK_TEX_SIZE
    x0 = max(0, int(round(rect.u0 * s)))
    x1 = min(s, int(round(rect.u1 * s)))
    y0 = max(0, int(round((1.0 - rect.v1) * s)))
    y1 = min(s, int(round((1.0 - rect.v0) * s)))
    return x0, x1, y0, y1, x1 - x0, y1 - y0


def _periodic_groove(v_frac: np.ndarray, n_cycles: int, width_v: float) -> np.ndarray:
    """Wrap-around periodic groove mask in [0, 1] with exact periodicity v=0 == v=1."""
    phase = (v_frac * n_cycles) % 1.0
    dist = np.minimum(phase, 1.0 - phase) / max(1e-5, width_v * n_cycles)
    return np.exp(-(dist ** 2))


def _value_noise_periodic_v(ph: int, pw: int, seed: int, scale_x: int = 10, scale_y: int = 32) -> np.ndarray:
    """Smooth wrap-around micro-variation texture periodic along vertical V axis (track length)."""
    rng = np.random.default_rng(seed)
    grid = rng.uniform(-1.0, 1.0, size=(scale_y, scale_x)).astype(np.float32)
    ys = np.linspace(0.0, scale_y, ph, endpoint=False)
    xs = np.linspace(0.0, scale_x - 1.0, pw, endpoint=False)
    y0 = np.floor(ys).astype(int) % scale_y
    x0 = np.floor(xs).astype(int)
    wy = (ys - np.floor(ys))[:, None]
    wx = (xs - x0)[None, :]
    y1 = (y0 + 1) % scale_y
    x1 = np.minimum(x0 + 1, scale_x - 1)
    return (
        grid[np.ix_(y0, x0)] * (1.0 - wy) * (1.0 - wx)
        + grid[np.ix_(y0, x1)] * (1.0 - wy) * wx
        + grid[np.ix_(y1, x0)] * wy * (1.0 - wx)
        + grid[np.ix_(y1, x1)] * wy * wx
    )


class TrackTextureSet:
    """Float32 [0,1] working buffers for the 4 CS2 track maps (1024x1024, no Emissive)."""

    def __init__(self, size: int = tspecs.TRACK_TEX_SIZE):
        self.size = size
        self.base = np.zeros((size, size, 4), dtype=np.float32)
        self.base[..., :3] = 0.45
        self.base[..., 3] = 1.0

        # MaskMap: R=Metallic, G=Coat, B=0(strict!), A=Glossiness
        self.mask = np.zeros((size, size, 4), dtype=np.float32)
        self.mask[..., 0] = 0.02
        self.mask[..., 1] = 0.00
        self.mask[..., 2] = 0.00
        self.mask[..., 3] = 0.24

        self.height = np.full((size, size), 0.50, dtype=np.float32)

        # ControlMask: RGB=0, A=SnowRemove (1=no snow, 0=snow accumulates)
        self.control = np.zeros((size, size, 4), dtype=np.float32)
        self.control[..., 3] = 1.0

    def apply_patch(
        self,
        rect: tspecs.UVRect,
        patch_base: np.ndarray,
        patch_mask: np.ndarray,
        patch_height: np.ndarray,
        patch_snow_remove: np.ndarray,
    ) -> None:
        x0, x1, y0, y1, pw, ph = _patch_dims(rect)
        assert patch_base.shape[:2] == (ph, pw), f"Patch {patch_base.shape[:2]} != {(ph, pw)}"

        self.base[y0:y1, x0:x1, :3] = patch_base
        self.mask[y0:y1, x0:x1, :] = patch_mask
        self.height[y0:y1, x0:x1] = patch_height
        self.control[y0:y1, x0:x1, 3] = patch_snow_remove

        # Horizontal-only 8 px UV dilation between vertical columns (preserves strict V-periodicity)
        pad = 8
        px0, px1 = max(0, x0 - pad), min(self.size, x1 + pad)
        for buf in (self.base[..., :3], self.mask, self.height, self.control[..., 3]):
            if px0 < x0:
                buf[y0:y1, px0:x0] = buf[y0:y1, x0 : x0 + 1]
            if x1 < px1:
                buf[y0:y1, x1:px1] = buf[y0:y1, x1 - 1 : x1]

    def export(self, out_dir: str, prefix: str) -> None:
        os.makedirs(out_dir, exist_ok=True)

        def to_u8(arr: np.ndarray) -> np.ndarray:
            return np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)

        self.mask[..., 2] = 0.0

        # Seamless wrap padding along vertical V axis; edge clamp along horizontal column boundaries
        h = self.height
        hp = np.pad(h, ((1, 1), (0, 0)), mode="wrap")
        hp = np.pad(hp, ((0, 0), (1, 1)), mode="edge")
        gx = (
            (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
        ) * 0.25
        gy = (
            (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
        ) * 0.25

        strength = 3.0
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


def build_guideway_top_patch(rect: tspecs.UVRect) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Column 1 (358 x 1024): Maglev top deck, V=longitudinal [0,1], U=width across 2.080 m."""
    _, _, _, _, pw, ph = _patch_dims(rect)
    u_1d = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    v_1d = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    v = np.broadcast_to(v_1d[:, None], (ph, pw))
    x_abs = np.abs(np.broadcast_to(((u_1d - 0.5) * 2.080)[None, :], (ph, pw)))

    noise = _value_noise_periodic_v(ph, pw, seed=101, scale_x=12, scale_y=32)
    c_concrete = np.array([0.565, 0.580, 0.600], dtype=np.float32)
    c_steel = np.array([0.320, 0.355, 0.395], dtype=np.float32)
    c_groove = np.array([0.220, 0.240, 0.265], dtype=np.float32)

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    rgb[...] = c_concrete[None, None, :] + 0.018 * noise[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.02
    mask[..., 3] = 0.24
    height = np.full((ph, pw), 0.50, dtype=np.float32) + 0.015 * noise

    # Prominent dark-brushed steel functional sliding rails (|x| in [0.68, 1.04] m)
    in_rail = smoothstep(0.665, 0.695, x_abs)
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - in_rail) + c_steel[c] * in_rail
    mask[in_rail > 0.5, 0] = 0.68
    mask[in_rail > 0.5, 3] = 0.56
    height[in_rail > 0.5] = 0.58

    # Dark recessed central conduit/sensor channel (|x| < 0.11 m) + twin drainage grooves (|x| ~ 0.54 m)
    in_center = 1.0 - smoothstep(0.095, 0.120, x_abs)
    drain = np.exp(-((x_abs - 0.54) / 0.022) ** 2)
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - in_center) + c_groove[c] * in_center
        rgb[..., c] = rgb[..., c] * (1.0 - 0.65 * drain) + c_groove[c] * (0.65 * drain)
    height += -0.05 * in_center - 0.14 * drain

    # 32 periodic transverse expansion seams + 64 fastener bolts along steel rails
    seam_32 = _periodic_groove(v, 32, 0.0018)
    bolt_64 = _periodic_groove(v + 0.5 / 64.0, 64, 0.0012) * (in_rail > 0.5)
    for c in range(3):
        rgb[..., c] *= 1.0 - 0.24 * seam_32 - 0.15 * bolt_64
    height -= 0.14 * seam_32 + 0.08 * bolt_64

    snow_remove = np.zeros((ph, pw), dtype=np.float32)
    return rgb, mask, height, snow_remove


def build_guideway_side_patch(rect: tspecs.UVRect) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Column 2 (236 x 1024): Plinth side + dark shadow neck + steel guidance rail, V=longitudinal."""
    _, _, _, _, pw, ph = _patch_dims(rect)
    u_1d = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    v_1d = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    v = np.broadcast_to(v_1d[:, None], (ph, pw))
    z_m = np.broadcast_to(
        (tspecs.GUIDEWAY_SOFFIT_Z + u_1d * (tspecs.GUIDEWAY_TOP_Z - tspecs.GUIDEWAY_SOFFIT_Z))[None, :],
        (ph, pw),
    )

    noise = _value_noise_periodic_v(ph, pw, seed=202, scale_x=10, scale_y=28)
    c_concrete = np.array([0.520, 0.535, 0.555], dtype=np.float32)
    c_neck = np.array([0.240, 0.260, 0.290], dtype=np.float32)
    c_rail = np.array([0.380, 0.410, 0.450], dtype=np.float32)

    vert_grad = np.clip((z_m - tspecs.GUIDEWAY_SOFFIT_Z) / 0.35, 0.0, 1.0)
    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    for c in range(3):
        rgb[..., c] = (c_concrete[c] * (0.86 + 0.14 * vert_grad)) + 0.016 * noise

    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.02
    mask[..., 3] = 0.24
    height = np.full((ph, pw), 0.50, dtype=np.float32) + 0.014 * noise

    # Deep recessed shadow neck below stator wing (z_m in [0.04, 0.36]) so T-beam pops in 3D
    in_neck = smoothstep(0.03, 0.07, z_m) * smoothstep(0.38, 0.34, z_m)
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - in_neck) + c_neck[c] * in_neck
    height -= 0.08 * in_neck

    # Brushed galvanized steel lateral guidance rail face (z_m in [0.38, 0.52])
    in_rail = smoothstep(0.365, 0.390, z_m)
    for c in range(3):
        rgb[..., c] = rgb[..., c] * (1.0 - in_rail) + c_rail[c] * in_rail
    mask[in_rail > 0.5, 0] = 0.65
    mask[in_rail > 0.5, 3] = 0.58
    height[in_rail > 0.5] = 0.58

    # Dark rubber damper seam at z_m = 0.395
    damper = np.exp(-((z_m - 0.395) / 0.014) ** 2)
    for c in range(3):
        rgb[..., c] *= 1.0 - 0.55 * damper
    height -= 0.12 * damper

    # 16 precast concrete plinth formwork joints + 32 guidance rail fasteners periodic along V
    seam_concrete = _periodic_groove(v, 16, 0.0022) * (1.0 - in_rail)
    seam_rail = _periodic_groove(v, 32, 0.0016) * in_rail
    for c in range(3):
        rgb[..., c] *= 1.0 - 0.22 * seam_concrete - 0.25 * seam_rail
    height -= 0.16 * seam_concrete + 0.14 * seam_rail

    snow_remove = np.ones((ph, pw), dtype=np.float32)
    return rgb, mask, height, snow_remove


def build_stator_under_patch(rect: tspecs.UVRect) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Column 3 (154 x 1024): Matte soffit + slatted long-stator iron-core packs, V=longitudinal."""
    _, _, _, _, pw, ph = _patch_dims(rect)
    u_1d = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    v_1d = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    u = np.broadcast_to(u_1d[None, :], (ph, pw))
    v = np.broadcast_to(v_1d[:, None], (ph, pw))

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    height = np.full((ph, pw), 0.50, dtype=np.float32)

    # Left band (u < 0.40): matte dark concrete plinth soffit
    rgb[..., 0] = 0.34
    rgb[..., 1] = 0.35
    rgb[..., 2] = 0.37
    mask[..., 0] = 0.02
    mask[..., 3] = 0.20

    # Right band (u >= 0.40): slatted dark long-stator iron-core packs (96 grooves periodic along V)
    in_stator = u >= 0.40
    slot = 0.5 + 0.5 * np.cos(v * 96.0 * 2.0 * np.pi)
    pack_gap = _periodic_groove(v, 32, 0.0020)
    for c, base_v in enumerate((0.145, 0.160, 0.185)):
        col = base_v + 0.065 * slot - 0.05 * pack_gap
        rgb[in_stator, c] = col[in_stator]
    mask[in_stator, 0] = 0.48
    mask[in_stator, 3] = 0.42
    stator_h = 0.36 + 0.28 * slot - 0.16 * pack_gap
    height[in_stator] = stator_h[in_stator]

    snow_remove = np.ones((ph, pw), dtype=np.float32)
    return rgb, mask, height, snow_remove


def build_concrete_bed_patch(rect: tspecs.UVRect) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Column 4 (164 x 1024): Dedicated darker weathered concrete ballast-cover bed, V=longitudinal."""
    _, _, _, _, pw, ph = _patch_dims(rect)
    u_1d = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    v_1d = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    u = np.broadcast_to(u_1d[None, :], (ph, pw))
    v = np.broadcast_to(v_1d[:, None], (ph, pw))

    noise = _value_noise_periodic_v(ph, pw, seed=404, scale_x=10, scale_y=36)
    c_bed = np.array([0.365, 0.380, 0.400], dtype=np.float32)

    rgb = np.empty((ph, pw, 3), dtype=np.float32)
    rgb[...] = c_bed[None, None, :] + 0.020 * noise[..., None]

    # Subtle outer kerb weathering + center expansion groove so 4m slab frames the lighter twin guideways
    edge_dark = np.clip((0.06 - u) / 0.06, 0.0, 1.0) + np.clip((u - 0.94) / 0.06, 0.0, 1.0)
    center_joint = np.exp(-((u - 0.50) / 0.018) ** 2)
    seam_16 = _periodic_groove(v, 16, 0.0022)
    for c in range(3):
        rgb[..., c] *= 1.0 - 0.14 * edge_dark - 0.16 * center_joint - 0.18 * seam_16

    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.02
    mask[..., 3] = 0.20

    height = np.full((ph, pw), 0.50, dtype=np.float32) + 0.015 * noise
    height -= 0.10 * center_joint + 0.12 * seam_16

    snow_remove = np.zeros((ph, pw), dtype=np.float32)
    return rgb, mask, height, snow_remove


def generate_shared_track_textures() -> None:
    print("Generating compact 1024x1024 8-bit 4-map V-periodic PBR atlas for Route B SMTGuideway...")
    ts = TrackTextureSet(tspecs.TRACK_TEX_SIZE)

    ts.apply_patch(tspecs.TRACK_UV_ATLAS["guideway_top"], *build_guideway_top_patch(tspecs.TRACK_UV_ATLAS["guideway_top"]))
    ts.apply_patch(tspecs.TRACK_UV_ATLAS["guideway_side"], *build_guideway_side_patch(tspecs.TRACK_UV_ATLAS["guideway_side"]))
    ts.apply_patch(tspecs.TRACK_UV_ATLAS["stator_under"], *build_stator_under_patch(tspecs.TRACK_UV_ATLAS["stator_under"]))
    ts.apply_patch(tspecs.TRACK_UV_ATLAS["concrete_bed"], *build_concrete_bed_patch(tspecs.TRACK_UV_ATLAS["concrete_bed"]))

    out_dir = os.path.join(tspecs.TRACK_EXPORT_ROOT, "SMTGuideway")
    ts.export(out_dir, "SMTGuideway")
    print(f"Exported 4 Route B track PNG maps (1024x1024) -> {out_dir}")


def main() -> None:
    generate_shared_track_textures()
    print("All Route B track textures generated successfully.")


if __name__ == "__main__":
    main()
