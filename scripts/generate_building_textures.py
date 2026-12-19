"""Generate realistic 2048x2048 8-bit 5-map PBR texture atlases for Phase 2.2 Buildings:
  - import_ready_buildings/SMTStation/ (Real Longyang Road Station materials, NO hardcoded text)
  - import_ready_buildings/SMTDepot/   (Real Shanghai Maglev Depot materials + CRRC fine ribbing)

Outputs per asset (5 PNGs, 2048x2048 RGBA, 8-bit):
  - <Name>_BaseColor.png
  - <Name>_ControlMask.png  (RGB=0, A=SnowRemove)
  - <Name>_Emissive.png     (RGB=night emissive glow, A=1)
  - <Name>_MaskMap.png      (R=Metallic, G=Coat, B=0 strict!, A=Glossiness)
  - <Name>_Normal.png       (OpenGL tangent-space +Y up normal map)
Includes 8 px UV dilation padding around every UV island to prevent mipmap seams.
"""

from __future__ import annotations

import os
import sys
from typing import Tuple

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import smt_building_specs as bspecs
from generate_textures import write_png_rgba8
from smt_specs import UVRect


def _patch_dims(rect: UVRect, size: int) -> Tuple[int, int, int, int, int, int]:
    x0 = max(0, int(round(rect.u0 * size)))
    x1 = min(size, int(round(rect.u1 * size)))
    y0 = max(0, int(round((1.0 - rect.v1) * size)))
    y1 = min(size, int(round((1.0 - rect.v0) * size)))
    return x0, x1, y0, y1, x1 - x0, y1 - y0


def _uv_grid(ph: int, pw: int) -> Tuple[np.ndarray, np.ndarray]:
    u_1d = (np.arange(pw, dtype=np.float32) + 0.5) / pw
    v_1d = 1.0 - (np.arange(ph, dtype=np.float32) + 0.5) / ph
    return np.broadcast_to(u_1d[None, :], (ph, pw)), np.broadcast_to(v_1d[:, None], (ph, pw))


def _value_noise(ph: int, pw: int, seed: int, scale_x: int = 16, scale_y: int = 16) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.uniform(-1.0, 1.0, size=(scale_y, scale_x)).astype(np.float32)
    ys = np.linspace(0.0, scale_y - 1.001, ph)
    xs = np.linspace(0.0, scale_x - 1.001, pw)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    wy = (ys - y0)[:, None]
    wx = (xs - x0)[None, :]
    y1 = np.minimum(y0 + 1, scale_y - 1)
    x1 = np.minimum(x0 + 1, scale_x - 1)
    return (
        grid[np.ix_(y0, x0)] * (1.0 - wy) * (1.0 - wx)
        + grid[np.ix_(y0, x1)] * (1.0 - wy) * wx
        + grid[np.ix_(y1, x0)] * wy * (1.0 - wx)
        + grid[np.ix_(y1, x1)] * wy * wx
    )


class BuildingTextureSet:
    """Float32 [0,1] buffers for CS2 5-map 2048x2048 building atlases."""

    def __init__(self, size: int = bspecs.BUILDING_TEX_SIZE):
        self.size = size
        self.occupied = np.zeros((size, size), dtype=bool)
        self.base = np.full((size, size, 4), [0.35, 0.37, 0.40, 1.0], dtype=np.float32)
        self.control = np.zeros((size, size, 4), dtype=np.float32)
        self.control[..., 3] = 1.0
        self.emissive = np.zeros((size, size, 4), dtype=np.float32)
        self.emissive[..., 3] = 1.0
        self.mask = np.zeros((size, size, 4), dtype=np.float32)
        self.mask[..., 3] = 0.25
        self.height = np.full((size, size), 0.50, dtype=np.float32)

    def apply_patch(
        self,
        rect: UVRect,
        rgb: np.ndarray,
        mask: np.ndarray,
        height: np.ndarray,
        emissive: np.ndarray,
        snow_remove: np.ndarray,
    ) -> None:
        x0, x1, y0, y1, pw, ph = _patch_dims(rect, self.size)
        assert rgb.shape == (ph, pw, 3), f"Expected {(ph, pw, 3)}, got {rgb.shape}"
        self.occupied[y0:y1, x0:x1] = True
        self.base[y0:y1, x0:x1, :3] = np.clip(rgb, 0.0, 1.0)
        self.mask[y0:y1, x0:x1, :] = np.clip(mask, 0.0, 1.0)
        self.mask[y0:y1, x0:x1, 2] = 0.0  # Strict CS2 MaskMap.B == 0
        self.height[y0:y1, x0:x1] = np.clip(height, 0.0, 1.0)
        self.emissive[y0:y1, x0:x1, :3] = np.clip(emissive, 0.0, 1.0)
        self.control[y0:y1, x0:x1, 3] = np.clip(snow_remove, 0.0, 1.0)

    def _dilate_padding(self, radius: int = 8) -> None:
        """Dilate occupied UV islands outward by `radius` pixels without crossing atlas borders."""
        occ = self.occupied.copy()
        for _ in range(radius):
            new_occ = occ.copy()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                shifted = np.roll(occ, shift=(dy, dx), axis=(0, 1))
                if dy == -1:
                    shifted[-1, :] = False
                elif dy == 1:
                    shifted[0, :] = False
                if dx == -1:
                    shifted[:, -1] = False
                elif dx == 1:
                    shifted[:, 0] = False

                fill_mask = shifted & (~new_occ)
                if not np.any(fill_mask):
                    continue
                for arr in (self.base, self.control, self.emissive, self.mask):
                    s_arr = np.roll(arr, shift=(dy, dx), axis=(0, 1))
                    arr[fill_mask] = s_arr[fill_mask]
                s_h = np.roll(self.height, shift=(dy, dx), axis=(0, 1))
                self.height[fill_mask] = s_h[fill_mask]
                new_occ |= fill_mask
            occ = new_occ

    def _compute_normal_rgba(self, strength: float = 3.2) -> np.ndarray:
        """Compute OpenGL (+Y up) tangent-space normal map via Sobel on height."""
        h = self.height
        hp = np.pad(h, 1, mode="edge")
        gx = (
            (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
            - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
        ) * 0.25 * strength
        gy = (
            (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
            - (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
        ) * 0.25 * strength
        nx = -gx
        ny = gy
        nz = np.ones_like(nx)
        inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
        rgba = np.empty((self.size, self.size, 4), dtype=np.float32)
        rgba[..., 0] = 0.5 + 0.5 * (nx * inv_len)
        rgba[..., 1] = 0.5 + 0.5 * (ny * inv_len)
        rgba[..., 2] = 0.5 + 0.5 * (nz * inv_len)
        rgba[..., 3] = 1.0
        return rgba

    def export(self, out_dir: str, prefix: str) -> None:
        self._dilate_padding(radius=8)
        self.mask[..., 2] = 0.0
        self.control[..., :3] = 0.0
        self.emissive[..., 3] = 1.0
        self.base[..., 3] = 1.0

        os.makedirs(out_dir, exist_ok=True)
        normal = self._compute_normal_rgba(strength=3.2)
        maps = (
            (f"{prefix}_BaseColor.png", self.base),
            (f"{prefix}_ControlMask.png", self.control),
            (f"{prefix}_Emissive.png", self.emissive),
            (f"{prefix}_MaskMap.png", self.mask),
            (f"{prefix}_Normal.png", normal),
        )
        for fname, arr in maps:
            u8 = np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)
            if fname.endswith("_MaskMap.png"):
                u8[..., 2] = 0
            write_png_rgba8(os.path.join(out_dir, fname), u8)


# ==============================================================================
# 1. SMTStation PBR Patches (Real Longyang Road Station)
# ==============================================================================
def build_station_textures() -> None:
    s = bspecs.BUILDING_TEX_SIZE
    ts = BuildingTextureSet(s)
    atlas = bspecs.STATION_UV_ATLAS

    # 1. plat_deck: brushed grey granite platform tiles + tactile warning edge strip
    _, _, _, _, pw, ph = _patch_dims(atlas["plat_deck"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 101, 24, 16)
    gx = np.exp(-(((u * 10.0) % 1.0 - 0.04) / 0.025) ** 2)
    gy = np.exp(-(((v * 6.0) % 1.0 - 0.04) / 0.028) ** 2)
    grout = np.maximum(gx, gy)
    rgb = np.array([0.52, 0.54, 0.56], dtype=np.float32)[None, None, :] + 0.025 * noise[..., None]
    rgb *= 1.0 - 0.22 * grout[..., None]
    safety = (v > 0.85) & (v < 0.94)
    rgb[safety] = np.array([0.82, 0.65, 0.14], dtype=np.float32)
    tactile = safety & (((u * 48.0) % 1.0) > 0.45)
    rgb[tactile] *= 0.85
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.04
    mask[..., 3] = 0.34 - 0.12 * grout
    height = 0.52 - 0.14 * grout + 0.03 * noise + 0.08 * tactile.astype(np.float32)
    ts.apply_patch(atlas["plat_deck"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 2. conc_pier: fluted cast-in-place architectural concrete piers & viaduct box girders
    _, _, _, _, pw, ph = _patch_dims(atlas["conc_pier"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 102, 18, 18)
    seam = np.exp(-(((v * 4.0) % 1.0 - 0.03) / 0.02) ** 2)
    rgb = np.array([0.48, 0.50, 0.53], dtype=np.float32)[None, None, :] + 0.026 * noise[..., None]
    rgb *= 1.0 - 0.16 * seam[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.02
    mask[..., 3] = 0.22
    height = 0.50 + 0.035 * noise - 0.12 * seam
    ts.apply_patch(atlas["conc_pier"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 3. shell_metal: smooth brushed pale silver-green ("磁浮绿") aluminum shell (ZERO wide blurry seams)
    _, _, _, _, pw, ph = _patch_dims(atlas["shell_metal"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 103, 24, 24)
    rgb = np.array([0.65, 0.72, 0.71], dtype=np.float32)[None, None, :] + 0.010 * noise[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.48
    mask[..., 1] = 0.22
    mask[..., 3] = 0.56
    height = np.full((ph, pw), 0.50, dtype=np.float32) + 0.008 * noise
    ts.apply_patch(atlas["shell_metal"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.full((ph, pw), 0.12, dtype=np.float32))

    # 4. arch_steel: bright white/silver painted structural tubular steel visor ribs & mullions
    _, _, _, _, pw, ph = _patch_dims(atlas["arch_steel"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 104, 10, 24)
    weld = np.exp(-(((v * 6.0) % 1.0 - 0.03) / 0.015) ** 2)
    rgb = np.array([0.78, 0.81, 0.84], dtype=np.float32)[None, None, :] + 0.016 * noise[..., None] - 0.12 * weld[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.65
    mask[..., 1] = 0.25
    mask[..., 3] = 0.64
    height = 0.52 - 0.10 * weld
    ts.apply_patch(atlas["arch_steel"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 5. glass_curtain: dark reflective blue-teal concourse glass with crisp sharp mullions (no blurry bands)
    _, _, _, _, pw, ph = _patch_dims(atlas["glass_curtain"], s)
    u, v = _uv_grid(ph, pw)
    mx = np.exp(-((np.minimum((u * 6.0) % 1.0, 1.0 - (u * 6.0) % 1.0)) / 0.009) ** 2)
    my = np.exp(-((np.minimum((v * 3.0) % 1.0, 1.0 - (v * 3.0) % 1.0)) / 0.010) ** 2)
    mull = np.clip(np.maximum(mx, my), 0.0, 1.0)
    glass_col = np.array([0.09, 0.21, 0.30], dtype=np.float32)[None, None, :] + 0.04 * v[..., None]
    mull_col = np.array([0.14, 0.16, 0.18], dtype=np.float32)[None, None, :]
    rgb = glass_col * (1.0 - mull[..., None]) + mull_col * mull[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.20 + 0.50 * mull
    mask[..., 1] = 0.85 * (1.0 - mull)
    mask[..., 3] = 0.90 - 0.45 * mull
    height = 0.46 + 0.18 * mull
    glow = (1.0 - mull) * (0.45 + 0.45 * (1.0 - np.abs(v - 0.48) * 1.4).clip(0.0, 1.0))
    em = np.empty((ph, pw, 3), dtype=np.float32)
    em[..., 0] = 0.62 * glow
    em[..., 1] = 0.72 * glow
    em[..., 2] = 0.82 * glow
    ts.apply_patch(atlas["glass_curtain"], rgb, mask, height, em, np.ones((ph, pw), dtype=np.float32))

    # 6. flank_louver: continuous horizontal silver-grey aluminum louver slats over dark glass strips
    _, _, _, _, pw, ph = _patch_dims(atlas["flank_louver"], s)
    u, v = _uv_grid(ph, pw)
    slat = 0.5 + 0.5 * np.cos(v * 20.0 * 2.0 * np.pi)
    slat_sharp = np.clip((slat - 0.35) / 0.30, 0.0, 1.0)
    rgb = (
        np.array([0.13, 0.18, 0.22], dtype=np.float32)[None, None, :] * (1.0 - slat_sharp[..., None])
        + np.array([0.65, 0.70, 0.72], dtype=np.float32)[None, None, :] * slat_sharp[..., None]
    )
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.25 + 0.40 * slat_sharp
    mask[..., 1] = 0.65 * (1.0 - slat_sharp)
    mask[..., 3] = 0.78 - 0.22 * slat_sharp
    height = 0.38 + 0.34 * slat_sharp
    em = np.array([0.38, 0.50, 0.58], dtype=np.float32)[None, None, :] * (1.0 - slat_sharp[..., None])
    ts.apply_patch(atlas["flank_louver"], rgb, mask, height, em, np.ones((ph, pw), dtype=np.float32))

    # 7. skylight: gridded translucent off-white/pale-grey polycarbonate crown spine
    _, _, _, _, pw, ph = _patch_dims(atlas["skylight"], s)
    u, v = _uv_grid(ph, pw)
    gx = np.exp(-(((u * 10.0) % 1.0 - 0.04) / 0.022) ** 2)
    gy = np.exp(-(((v * 14.0) % 1.0 - 0.04) / 0.022) ** 2)
    grid = np.clip(np.maximum(gx, gy), 0.0, 1.0)
    rgb = np.array([0.78, 0.84, 0.88], dtype=np.float32)[None, None, :] * (1.0 - 0.45 * grid[..., None])
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.14 + 0.45 * grid
    mask[..., 1] = 0.55 * (1.0 - grid)
    mask[..., 3] = 0.80 - 0.35 * grid
    height = 0.48 + 0.16 * grid
    em = np.array([0.66, 0.78, 0.86], dtype=np.float32)[None, None, :] * (1.0 - grid[..., None])
    ts.apply_patch(atlas["skylight"], rgb, mask, height, em, np.full((ph, pw), 0.25, dtype=np.float32))

    # 8. inner_teal: Longyang muted teal-green acoustic curved ceiling panels inside station shell
    _, _, _, _, pw, ph = _patch_dims(atlas["inner_teal"], s)
    u, v = _uv_grid(ph, pw)
    gx = np.exp(-(((u * 8.0) % 1.0 - 0.03) / 0.018) ** 2)
    gy = np.exp(-(((v * 8.0) % 1.0 - 0.03) / 0.018) ** 2)
    seam = np.maximum(gx, gy)
    rgb = np.array([0.16, 0.42, 0.40], dtype=np.float32)[None, None, :] * (1.0 - 0.20 * seam[..., None])
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.18
    mask[..., 3] = 0.40
    height = 0.50 - 0.10 * seam
    ts.apply_patch(atlas["inner_teal"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 9. podium_panel: clean architectural silver-grey composite facade (zero blurry seam smudges)
    _, _, _, _, pw, ph = _patch_dims(atlas["podium_panel"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 109, 20, 20)
    rgb = np.array([0.68, 0.69, 0.71], dtype=np.float32)[None, None, :] + 0.012 * noise[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.30
    mask[..., 3] = 0.46
    height = np.full((ph, pw), 0.50, dtype=np.float32) + 0.01 * noise
    ts.apply_patch(atlas["podium_panel"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    out_dir = os.path.join(bspecs.BUILDING_EXPORT_ROOT, bspecs.STATION_ASSET_NAME)
    ts.export(out_dir, bspecs.STATION_ASSET_NAME)
    print(f"Exported 5 Station PNG maps (2048x2048) -> {out_dir}")


# ==============================================================================
# 2. SMTDepot PBR Patches (Real Shanghai Maglev Maintenance Base)
# ==============================================================================
def build_depot_textures() -> None:
    s = bspecs.BUILDING_TEX_SIZE
    ts = BuildingTextureSet(s)
    atlas = bspecs.DEPOT_UV_ATLAS

    # 1. conc_plinth: architectural concrete dado & foundation plinth
    _, _, _, _, pw, ph = _patch_dims(atlas["conc_plinth"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 201, 16, 16)
    seam = np.exp(-(((u * 6.0) % 1.0 - 0.03) / 0.02) ** 2)
    rgb = np.array([0.46, 0.47, 0.49], dtype=np.float32)[None, None, :] + 0.026 * noise[..., None] - 0.14 * seam[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.02
    mask[..., 3] = 0.22
    height = 0.50 + 0.035 * noise - 0.12 * seam
    ts.apply_patch(atlas["conc_plinth"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 2. depot_floor: clean slate epoxy workshop slab with yellow hazard stripe
    _, _, _, _, pw, ph = _patch_dims(atlas["depot_floor"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 202, 20, 20)
    rgb = np.array([0.38, 0.41, 0.44], dtype=np.float32)[None, None, :] + 0.02 * noise[..., None]
    hazard = (v < 0.10) | (v > 0.90)
    rgb[hazard] = np.array([0.80, 0.63, 0.15], dtype=np.float32)
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.05
    mask[..., 3] = 0.42
    height = 0.50 + 0.02 * noise
    ts.apply_patch(atlas["depot_floor"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 3. white_panel: clean uniform off-white architectural composite cladding (no blurry streaks)
    _, _, _, _, pw, ph = _patch_dims(atlas["white_panel"], s)
    u, v = _uv_grid(ph, pw)
    noise = _value_noise(ph, pw, 203, 20, 20)
    rgb = np.array([0.79, 0.81, 0.83], dtype=np.float32)[None, None, :] + 0.010 * noise[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.16
    mask[..., 1] = 0.16
    mask[..., 3] = 0.46
    height = np.full((ph, pw), 0.50, dtype=np.float32) + 0.01 * noise
    ts.apply_patch(atlas["white_panel"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 4. fine_ribbed: CRRC-style crisp uniform vertical architectural flutes (no dark horizontal smudges)
    _, _, _, _, pw, ph = _patch_dims(atlas["fine_ribbed"], s)
    u, v = _uv_grid(ph, pw)
    rib = 0.5 + 0.5 * np.cos(u * 48.0 * 2.0 * np.pi)
    rgb = np.array([0.82, 0.84, 0.87], dtype=np.float32)[None, None, :] - 0.070 * rib[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.32
    mask[..., 3] = 0.52 - 0.10 * rib
    height = 0.48 + 0.22 * rib
    ts.apply_patch(atlas["fine_ribbed"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 5. ribbon_glass: deep reflective dark blue-teal architectural window glass + fine mullions (NO cream blocks)
    _, _, _, _, pw, ph = _patch_dims(atlas["ribbon_glass"], s)
    u, v = _uv_grid(ph, pw)
    mx = np.exp(-(((u * 6.0) % 1.0 - 0.03) / 0.018) ** 2)
    my = np.exp(-(((v * 2.0) % 1.0 - 0.04) / 0.020) ** 2)
    mull = np.clip(np.maximum(mx, my), 0.0, 1.0)
    # Cool sky-reflected dark teal-navy glass day tint
    glass = np.array([0.08, 0.19, 0.27], dtype=np.float32)[None, None, :] + 0.06 * v[..., None]
    frame = np.array([0.12, 0.14, 0.16], dtype=np.float32)[None, None, :]
    rgb = glass * (1.0 - mull[..., None]) + frame * mull[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.16 + 0.55 * mull
    mask[..., 1] = 0.90 * (1.0 - mull)
    mask[..., 3] = 0.92 - 0.50 * mull
    height = 0.45 + 0.20 * mull
    # Warm-amber subtle workshop night interior behind glass (only visible when Emissive fires at night)
    glow = (1.0 - mull) * (0.45 + 0.35 * (1.0 - np.abs(v - 0.45) * 1.3).clip(0.0, 1.0))
    em = np.array([0.78, 0.72, 0.56], dtype=np.float32)[None, None, :] * glow[..., None]
    ts.apply_patch(atlas["ribbon_glass"], rgb, mask, height, em, np.ones((ph, pw), dtype=np.float32))

    # 6. portal_door: dark charcoal-green vertical-ribbed sectional portal doors & jambs
    _, _, _, _, pw, ph = _patch_dims(atlas["portal_door"], s)
    u, v = _uv_grid(ph, pw)
    louver = 0.5 + 0.5 * np.cos(v * 24.0 * 2.0 * np.pi)
    rgb = np.array([0.16, 0.20, 0.22], dtype=np.float32)[None, None, :] - 0.04 * louver[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.58
    mask[..., 3] = 0.48
    height = 0.50 + 0.14 * louver
    ts.apply_patch(atlas["portal_door"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 7. roof_blue: crisp uniform royal-blue fine longitudinal metal shed roof (ZERO dark smudged bars)
    _, _, _, _, pw, ph = _patch_dims(atlas["roof_blue"], s)
    u, v = _uv_grid(ph, pw)
    rib = 0.5 + 0.5 * np.cos(u * 32.0 * 2.0 * np.pi)
    rgb = np.array([0.11, 0.35, 0.67], dtype=np.float32)[None, None, :] - 0.025 * rib[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.38
    mask[..., 1] = 0.25
    mask[..., 3] = 0.52
    height = 0.48 + 0.14 * rib
    ts.apply_patch(atlas["roof_blue"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.full((ph, pw), 0.10, dtype=np.float32))

    # 8. teal_fascia: muted deep teal-green (#00706B) horizontal parapet fascia band
    _, _, _, _, pw, ph = _patch_dims(atlas["teal_fascia"], s)
    u, v = _uv_grid(ph, pw)
    seam_u = np.exp(-(((u * 8.0) % 1.0 - 0.03) / 0.016) ** 2)
    rgb = np.array([0.02, 0.43, 0.41], dtype=np.float32)[None, None, :] * (1.0 - 0.15 * seam_u[..., None])
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.35
    mask[..., 1] = 0.40
    mask[..., 3] = 0.64
    height = 0.50 - 0.10 * seam_u
    ts.apply_patch(atlas["teal_fascia"], rgb, mask, height, np.zeros((ph, pw, 3), dtype=np.float32), np.ones((ph, pw), dtype=np.float32))

    # 9. smt_logo: official brushed metallic deep sea-teal (#00706B) 3D extruded emblem & letters
    _, _, _, _, pw, ph = _patch_dims(atlas["smt_logo"], s)
    u, v = _uv_grid(ph, pw)
    brush = _value_noise(ph, pw, 209, 48, 8)
    rgb = np.array([0.02, 0.44, 0.42], dtype=np.float32)[None, None, :] + 0.018 * brush[..., None]
    mask = np.zeros((ph, pw, 4), dtype=np.float32)
    mask[..., 0] = 0.82
    mask[..., 1] = 0.55
    mask[..., 3] = 0.78
    height = 0.54 + 0.02 * brush
    # Subtle backlit emerald-teal halo for night legibility
    em = np.array([0.03, 0.38, 0.36], dtype=np.float32)[None, None, :] * np.ones((ph, pw, 1), dtype=np.float32)
    ts.apply_patch(atlas["smt_logo"], rgb, mask, height, em, np.ones((ph, pw), dtype=np.float32))

    out_dir = os.path.join(bspecs.BUILDING_EXPORT_ROOT, bspecs.DEPOT_ASSET_NAME)
    ts.export(out_dir, bspecs.DEPOT_ASSET_NAME)
    print(f"Exported 5 Depot PNG maps (2048x2048) -> {out_dir}")


def main() -> None:
    build_station_textures()
    build_depot_textures()
    print("All realistic Phase 2.2 2048x2048 PBR textures generated successfully.")


if __name__ == "__main__":
    main()
