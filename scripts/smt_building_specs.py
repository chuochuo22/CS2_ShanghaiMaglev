"""Geometry specifications, CS2 coordinate conversions, train-corridor clearance envelopes,
and UV atlases for Phase 2 Step 2.2 Realistic Shanghai Maglev Buildings:
  - SMTStation (Real Longyang Road elliptical tubular shell + 45-deg open lattice visor)
  - SMTDepot   (Real Shanghai Maglev Maintenance Base stepped industrial hall + 3D SMT Logo)
"""

import os
from dataclasses import dataclass
from typing import Dict, Tuple

from smt_specs import PROJECT_ROOT, UVRect


BUILDING_EXPORT_ROOT = os.path.join(PROJECT_ROOT, "import_ready_buildings")
BUILDING_TEX_SIZE = 2048

STATION_ASSET_NAME = "SMTStation"
DEPOT_ASSET_NAME = "SMTDepot"


def cs2_to_blender(x_cs2: float, y_cs2: float, z_cs2: float) -> Tuple[float, float, float]:
    """Convert CS2 mesh-local coords (X=width, Y=up, Z=depth/front) to Blender export coords.

    Verified against export_single_fbx(axis_forward='-Z', axis_up='Y', global_scale=0.01)
    with pre-scale 100.0 and raw FBX node verification:
      Blender (X_bl, Y_bl, Z_bl) -> CS2 (-X_bl, Z_bl, -Y_bl)
      CS2     (X_cs2, Y_cs2, Z_cs2) -> Blender (-X_cs2, -Z_cs2, Y_cs2)
    """
    return (-float(x_cs2), -float(z_cs2), float(y_cs2))


def blender_to_cs2(x_bl: float, y_bl: float, z_bl: float) -> Tuple[float, float, float]:
    """Inverse of cs2_to_blender for verification assertions."""
    return (-float(x_bl), float(z_bl), -float(y_bl))


@dataclass(frozen=True)
class CS2BoxCorridor:
    """Axis-aligned clearance box in CS2 mesh-local coordinates (meters)."""

    name: str
    x_min: float
    x_max: float
    y_min: float
    y_max: float
    z_min: float
    z_max: float

    def contains_point(self, x: float, y: float, z: float, eps: float = 1e-4) -> bool:
        return (
            (self.x_min + eps) < x < (self.x_max - eps)
            and (self.y_min + eps) < y < (self.y_max - eps)
            and (self.z_min + eps) < z < (self.z_max - eps)
        )


# ==============================================================================
# 1. SMTStation (matches SubwayStationElevated02: m_Meshes[0].m_Position = (24, 0, 0))
# ==============================================================================
STATION_CORE_HALF_LEN = 74.000
STATION_APPROACH_HALF_LEN = 88.0
STATION_TRACK_Y = 10.000
STATION_PLATFORM_TOP_Y = 10.850
STATION_PLATFORM_BOT_Y = 9.350

# Four individual maglev guideway centerlines (2 double tracks, ±2.0 m gauge offset)
STATION_TRACK_Z_PAIR_A = (3.744, 7.744)
STATION_TRACK_Z_PAIR_B = (-11.777, -7.777)
STATION_TRACK_ZS = STATION_TRACK_Z_PAIR_B + STATION_TRACK_Z_PAIR_A

# Platform Z bands leaving >= 30 cm clearance beyond ±1.64 m maglev carbody envelope
STATION_PLAT_REAR_Z = (-18.60, -13.72)    # Rear side platform
STATION_PLAT_ISLAND_Z = (-5.84, 1.80)     # Central island platform
STATION_PLAT_FRONT_Z = (9.68, 14.80)      # Front side platform
STATION_PLATFORMS_Z = (STATION_PLAT_REAR_Z, STATION_PLAT_ISLAND_Z, STATION_PLAT_FRONT_Z)

# Elliptical tubular shell cross-section centered at (Z_mid=-1.90, Y_mid=13.80)
STATION_SHELL_Z_MID = -1.90
STATION_SHELL_Y_MID = 13.80
STATION_SHELL_RZ_OUT = 18.60    # Z in [-20.50, +16.70]
STATION_SHELL_RY_OUT = 7.40     # Y_crown = 21.20
STATION_SHELL_RZ_IN = 17.95
STATION_SHELL_RY_IN = 6.75

# Lower recessed concourse podium (narrower than overhanging elliptical belly)
STATION_HALL_X_HALF = 38.0
STATION_HALL_Z_MIN = -15.80
STATION_HALL_Z_MAX = 12.60
STATION_HALL_ROOF_Y = 8.60

# Strict train sweep corridors for SMTStation:
# Train width ±1.64 m -> reserve ±1.86 m around rail center; height Y=[9.85, 15.10]
STATION_CLEARANCE_CORRIDORS = tuple(
    CS2BoxCorridor(
        name=f"StationTrack_{idx}_{z_c:+.3f}",
        x_min=-STATION_APPROACH_HALF_LEN,
        x_max=STATION_APPROACH_HALF_LEN,
        y_min=9.85,
        y_max=15.10,
        z_min=z_c - 1.86,
        z_max=z_c + 1.86,
    )
    for idx, z_c in enumerate(STATION_TRACK_ZS)
)


# ==============================================================================
# 2. SMTDepot (matches SubwayYard02: m_Meshes[0].m_Position = (0, 0, 20))
# ==============================================================================
DEPOT_HALF_WIDTH = 12.600         # Outer side workshop wings X in [-12.6, +12.6]
DEPOT_HIGHBAY_HALF_W = 10.400     # Central tall high-bay X in [-10.4, +10.4]
DEPOT_Z_REAR = -82.000
DEPOT_Z_BAY_END = 59.400          # Strictly past +58.80 track clearance!
DEPOT_Z_FRONT = 64.200            # Road-facing control headhouse facade
DEPOT_WING_EAVE_Y = 8.400         # Lower 2-story flanking wings parapet
DEPOT_HALL_EAVE_Y = 12.600        # High-bay parapet
DEPOT_ADMIN_ROOF_Y = 14.400       # Front control headhouse parapet
DEPOT_BAY_HEIGHT_Y = 6.500        # Hollow train bay opening Y in [0.0, 6.50]
DEPOT_BAY_HALF_W = 2.650          # Hollow bay width ±2.65 m around X = ±5.30

DEPOT_TRACK_XS = (-5.300, 5.300)
DEPOT_TRACK_Z_START = -117.000
DEPOT_TRACK_Z_END = 58.000

DEPOT_CLEARANCE_CORRIDORS = tuple(
    CS2BoxCorridor(
        name=f"DepotTrack_{idx}_{x_c:+.2f}",
        x_min=x_c - 2.05,
        x_max=x_c + 2.05,
        y_min=0.02,
        y_max=6.15,
        z_min=-120.0,
        z_max=58.80,
    )
    for idx, x_c in enumerate(DEPOT_TRACK_XS)
)


# ==============================================================================
# 3. 2048x2048 Building UV Atlases (9 zones each, >= 16 px inter-island margin for 8 px dilation)
# ==============================================================================
STATION_UV_ATLAS: Dict[str, UVRect] = {
    # Row 1 (V 0.68..0.98)
    "plat_deck": UVRect(0.02, 0.69, 0.32, 0.98),       # Granite platform tiles + tactile band
    "conc_pier": UVRect(0.35, 0.69, 0.65, 0.98),       # Hammerhead concrete piers & viaduct beams
    "shell_metal": UVRect(0.68, 0.69, 0.98, 0.98),     # Cool silver-green ("磁浮绿") aluminum shell
    # Row 2 (V 0.35..0.65)
    "arch_steel": UVRect(0.02, 0.36, 0.32, 0.65),      # White/silver visor tubular ribs & columns
    "glass_curtain": UVRect(0.35, 0.36, 0.65, 0.65),   # Dark-framed recessed concourse curtain wall
    "flank_louver": UVRect(0.68, 0.36, 0.98, 0.65),    # Slatted silver louver slats over dark glass
    # Row 3 (V 0.02..0.32)
    "skylight": UVRect(0.02, 0.02, 0.32, 0.32),        # Gridded translucent polycarbonate skylight
    "inner_teal": UVRect(0.35, 0.02, 0.65, 0.32),      # Longyang muted teal-green interior ceiling
    "podium_panel": UVRect(0.68, 0.02, 0.98, 0.32),    # Warm-grey podium stone/alu grid + clean fascia
}

DEPOT_UV_ATLAS: Dict[str, UVRect] = {
    # Row 1 (V 0.68..0.98)
    "conc_plinth": UVRect(0.02, 0.69, 0.32, 0.98),     # Architectural concrete dado plinth & base
    "depot_floor": UVRect(0.35, 0.69, 0.65, 0.98),     # Slate epoxy workshop floor & yellow border
    "white_panel": UVRect(0.68, 0.69, 0.98, 0.98),     # Flat pale warm-grey composite wall panels
    # Row 2 (V 0.35..0.65)
    "fine_ribbed": UVRect(0.02, 0.36, 0.32, 0.65),     # CRRC-style crisp fine vertical metal flutes
    "ribbon_glass": UVRect(0.35, 0.36, 0.65, 0.65),    # Reflective dark blue-teal ribbon windows
    "portal_door": UVRect(0.68, 0.36, 0.98, 0.65),     # Dark grey-green ribbed roll-up door headers
    # Row 3 (V 0.02..0.32)
    "roof_blue": UVRect(0.02, 0.02, 0.32, 0.32),       # Real Shanghai depot cobalt/royal-blue metal roof
    "teal_fascia": UVRect(0.35, 0.02, 0.65, 0.32),     # Muted deep teal-green (#00706B) parapet trim
    "smt_logo": UVRect(0.68, 0.02, 0.98, 0.32),        # Brushed satin teal-green metallic finish for 3D logo
}
