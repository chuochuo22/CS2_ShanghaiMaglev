"""Shared dimensional, cross-section, and UV atlas specs for Shanghai Maglev Phase 2 Route B Guideway."""

from __future__ import annotations

import os
import sys
from typing import Dict, List, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from smt_specs import PROJECT_ROOT, UVRect

TRACK_EXPORT_ROOT = os.path.join(PROJECT_ROOT, "import_ready_track")

# ---------------------------------------------------------------------------
# Route B Guideway Constants (sits on top of vanilla Subway deck/ballast, Z=0 datum)
# ---------------------------------------------------------------------------
# Exact 64.0 m length matching vanilla Subway Rails Mesh (m_Bounds.z = [-32.0, +32.0])
GUIDEWAY_LENGTH = 64.000
GUIDEWAY_HALF_LEN = GUIDEWAY_LENGTH * 0.5  # 32.000 m
DOUBLE_TRACK_SPACING = 4.000  # vanilla Double Subway Track lane centers at X = +-2.00 m

# Vertical heights relative to CS2 NetLane datum (Z = 0.000):
# - Upper stator deck (Z=+0.520) fits cleanly inside Phase 1 train pocket (ceiling +0.600 -> 8.0 cm air gap)
# - Shallow plinth base (Z=-0.250) embeds inside vanilla deck without poking under elevated slabs
# - Separate SMTConcreteBed (4.00 m wide, Z=[-0.250, -0.130]) covers sandy ballast & hides in switches (RequireClear=true)
GUIDEWAY_TOP_Z = 0.520
GUIDEWAY_SOFFIT_Z = -0.250
GUIDEWAY_SLAB_HALF_W = 2.000
GUIDEWAY_SLAB_INNER_W = 2.000  # Inner median edge (meets X=0.00 centerline cleanly)
GUIDEWAY_SLAB_OUTER_W = 3.050  # Outer edge extends +1.05 m across full 1m Subway Shoulder 2 into parapet inner face
GUIDEWAY_SLAB_TOP_Z = -0.130  # 7.0 cm above vanilla -0.20 m ballast, 21.0 cm below train skirt +0.08 m
GUIDEWAY_BASE_HALF_W = 0.980  # 1.96 m wide flared plinth base

# Narrow T-guideway symmetric right-half cross-section (X in [0, 1.14], 16-pt closed contour)
# Every point with Z > 0.08 clears the Phase 1 train pocket by >= 8.0 cm (checked in verify_track_assets.py).
GUIDEWAY_RIGHT_PROFILE: List[Tuple[float, float, str]] = [
    (0.000, -0.250, "soffit"),    # 0: Plinth base centerline (embedded inside vanilla deck)
    (0.980, -0.250, "soffit"),    # 1: Flared concrete plinth base outer edge (1.96 m wide)
    (0.940,  0.020, "side"),      # 2: Concrete plinth shoulder right above vanilla rail bed
    (0.900,  0.140, "side"),      # 3: Recessed concrete neck below stator wing
    (0.900,  0.330, "stator"),    # 4: Long-stator wing root
    (1.140,  0.380, "stator"),    # 5: Long-stator pack outer bottom bevel (2.28 m wing width)
    (1.140,  0.450, "rail"),      # 6: Vertical lateral guidance rail face
    (1.040,  0.520, "top"),       # 7: Top functional deck outer bevel (2.08 m flat deck)
    (0.000,  0.520, "top"),       # 8: Top functional deck centerline
]

# ---------------------------------------------------------------------------
# Dedicated 1024x1024 1:1 Square PBR Atlas (4 vertical V-periodic columns)
# CS2 SG_CurvedShader scales/wraps V (uv.y) along the spline curve length.
# ---------------------------------------------------------------------------
TRACK_TEX_SIZE = 1024
TRACK_UV_ATLAS: Dict[str, UVRect] = {
    "guideway_top": UVRect(0.01, 0.00, 0.36, 1.00),   # Top Maglev functional deck (358 x 1024 px)
    "guideway_side": UVRect(0.39, 0.00, 0.62, 1.00),  # Concrete plinth + recessed neck + guidance rail (236 x 1024 px)
    "stator_under": UVRect(0.65, 0.00, 0.80, 1.00),   # Long-stator iron-core packs + soffit (154 x 1024 px)
    "concrete_bed": UVRect(0.83, 0.00, 0.99, 1.00),   # Darker weathered viaduct concrete bed (164 x 1024 px)
}


def build_guideway_contour(y: float) -> List[Tuple[float, float, float, str]]:
    """Return 16-point closed cross-section contour (x, y, z, tag) at longitudinal station y."""
    right_pts = [(rx, y, rz, tag) for rx, rz, tag in GUIDEWAY_RIGHT_PROFILE]
    full_pts = list(right_pts)
    for i in range(len(right_pts) - 2, 0, -1):
        rx, y_v, rz, tag = right_pts[i]
        full_pts.append((-rx, y_v, rz, tag))
    return full_pts


def build_concrete_bed_contour(y: float) -> List[Tuple[float, float, float, str]]:
    """Return 4-pt asymmetric contour: inner +2.00 m (CS2 -X median), outer -3.05 m (CS2 +X shoulder)."""
    return [
        ( GUIDEWAY_SLAB_INNER_W, y, GUIDEWAY_SOFFIT_Z,   "bot"),
        ( GUIDEWAY_SLAB_INNER_W, y, GUIDEWAY_SLAB_TOP_Z, "top"),
        (-GUIDEWAY_SLAB_OUTER_W, y, GUIDEWAY_SLAB_TOP_Z, "top"),
        (-GUIDEWAY_SLAB_OUTER_W, y, GUIDEWAY_SOFFIT_Z,   "bot"),
    ]


def reduce_guideway_indices(lod_level: int) -> List[int]:
    """Bilaterally symmetric index subset for SMTGuideway LODs preserving outer clearances."""
    if lod_level == 0:
        return list(range(16))
    if lod_level == 1:
        # 12 pts: keeps soffit +-0.98, shoulder +-0.94, stator wing +-1.14, deck +-1.04 & center
        return [0, 1, 2, 4, 5, 7, 8, 9, 11, 12, 14, 15]
    # LOD2 (8 pts): minimal T-plinth preserving exact height/width bounds
    return [0, 1, 5, 7, 8, 9, 11, 15]
