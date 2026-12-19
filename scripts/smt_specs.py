"""Shared dimensional, cross-section, UV atlas, and livery specifications for Shanghai Maglev (SMT / Transrapid 08)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

PROJECT_ROOT = r"C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev"

# Blender / CS2 scale: 1 unit = 1 meter
# Coordinate system inside Blender:
#   X: Lateral (-X left/port when facing -Y nose, +X right/starboard)
#   Y: Longitudinal (-Y = forward / nose tip, +Y = rear / gangway)
#   Z: Vertical (0 = track/ground datum, +Z = up)

END_CAR_LENGTH = 27.196
MID_CAR_LENGTH = 24.768

END_HALF_LEN = END_CAR_LENGTH * 0.5   # 13.598
MID_HALF_LEN = MID_CAR_LENGTH * 0.5   # 12.384

MAX_HALF_WIDTH = 1.64     # 3.28 m max width (<= 3.30 m CS2 subway platform clearance)
SKIRT_HALF_WIDTH = 1.55   # 3.10 m at skirt lip
CAVITY_HALF_WIDTH = 1.23  # 2.46 m internal guideway pocket width
SKIRT_Z_MIN = 0.08        # >= 0.08 m clears CS2 0.05 m auto-wheel check & rail ballast
CAVITY_Z_TOP = 0.60       # Guideway pocket ceiling
ROOF_Z_MAX = 4.00         # Main fuselage crown
ANTENNA_Z_MAX = 4.24      # Shark-fin peak (< 4.30 m CS2 subway tunnel clearance)

# Nose transition on EndCar: 4.95 m smooth quarter-ellipse curved-plane nose (Y in [-13.598, -8.65])
END_NOSE_START_Y = -8.65
END_NOSE_TIP_Y = -END_HALF_LEN  # -13.598
NOSE_UV_VISOR_U = 0.36
NOSE_UV_BUMPER_U = 0.84

# Recessed narrowed accordion gangway bellows depth at each coupling end (0.68 m combined clearance)
GANGWAY_DEPTH = 0.34

# Cross-section profile definition (symmetric right half X >= 0, ordered from underside center to roof crown).
RIGHT_HALF_PROFILE: List[Tuple[float, float, str]] = [
    # Underside U-channel guideway pocket (center -> inner side -> inner lip -> outer skirt bottom)
    (0.000, 0.600, "underside"),
    (1.110, 0.600, "underside"),
    (1.230, 0.480, "underside"),
    (1.260, 0.140, "underside"),
    (1.300, 0.080, "underside"),
    # Outer skirt bottom -> tall nearly-vertical sides -> rounded upper shoulder -> exact 10-deg circular roof arc
    (1.550, 0.080, "side"),
    (1.605, 0.240, "side"),
    (1.632, 0.500, "side"),
    (1.640, 0.800, "side"),   # platform height (3.28 m max width)
    (1.635, 1.250, "side"),
    (1.615, 1.700, "side"),   # stripe belt area
    (1.580, 2.680, "side"),   # window band top
    (1.535, 3.280, "side"),   # high upper side wall
    (1.460, 3.600, "side"),   # rounded upper shoulder
    (1.320, 3.767, "side"),   # roof arc endpoint (exact 10.00 deg chord angle)
    # Exact 10-deg circular roof arc (a=1.320 m, h=0.2328 m, R=3.8594 m)
    (0.990, 3.871, "roof"),
    (0.660, 3.943, "roof"),
    (0.330, 3.986, "roof"),
    (0.000, 4.000, "roof"),
]

SIDE_START_IDX = 5   # (1.550, 0.080)
SIDE_END_IDX = 14    # (1.320, 3.767)
ROOF_START_IDX = 14  # (1.320, 3.767)
ROOF_END_IDX = 18    # (0.000, 4.000)

SIDE_Z_BOTTOM = 0.080
SIDE_Z_TOP = 3.767

# Exact Z-coordinates of livery features on the constant-section side wall
Z_SKIRT_TOP = 0.78
Z_COOLING_VENT_BOT = 0.89
Z_COOLING_VENT_TOP = 1.05
Z_PINSTRIPE_BOT = 1.16
Z_PINSTRIPE_TOP = 1.195
Z_ORANGE_BOT = 1.25
Z_ORANGE_TOP = 1.355
Z_TEAL_BOT = 1.405
Z_TEAL_TOP = 1.625
Z_WINBAND_BOT = 1.705
Z_WIN_GLASS_BOT = 1.805
Z_WIN_GLASS_TOP = 2.625
Z_WINBAND_TOP = 2.720

# Door Z range
Z_DOOR_BOT = 0.80
Z_DOOR_TOP = 2.72
Z_DOOR_GLASS_BOT = 1.79
Z_DOOR_GLASS_TOP = 2.60


@dataclass(frozen=True)
class UVRect:
    u0: float
    v0: float
    u1: float
    v1: float

    def map_uv(self, s: float, t: float) -> Tuple[float, float]:
        s_clamped = max(0.0, min(1.0, s))
        t_clamped = max(0.0, min(1.0, t))
        return (
            self.u0 + s_clamped * (self.u1 - self.u0),
            self.v0 + t_clamped * (self.v1 - self.v0),
        )


# Dedicated non-overlapping UV atlas regions inside [0, 1] x [0, 1]
# Shared single 2048x2048 atlas for both SMTEndCar and SMTMidCar with left-right mirrored side UVs
UV_ATLAS: Dict[str, UVRect] = {
    "end_side": UVRect(0.01, 0.64, 0.99, 0.99),          # SMTEndCar left+right mirrored (2007x717 px)
    "mid_side": UVRect(0.01, 0.28, 0.99, 0.63),          # SMTMidCar left+right mirrored (2007x717 px)
    "roof": UVRect(0.01, 0.01, 0.54, 0.26),              # Shared roof (EndCar full; MidCar maps [0.38..0.96])
    "front_nose": UVRect(0.56, 0.01, 0.83, 0.26),        # SMTEndCar unmirrored front nose (553x512 px)
    "gangway_underside": UVRect(0.85, 0.01, 0.99, 0.26), # Shared bellows & underside pocket (287x512 px)
}

# Front nose planar projection bounds (world X and Z -> UV [0, 1]^2 inside front_nose)
FRONT_PROJ_X_HALF = 1.56
FRONT_PROJ_Z_MIN = 0.60
FRONT_PROJ_Z_MAX = 3.60


def project_front_nose_st(x: float, z: float) -> Tuple[float, float]:
    """Project (x, z) onto [0, 1]^2 for the front_nose UV patch."""
    s = 0.5 + x / (2.0 * FRONT_PROJ_X_HALF)
    t = (z - FRONT_PROJ_Z_MIN) / (FRONT_PROJ_Z_MAX - FRONT_PROJ_Z_MIN)
    return (max(0.0, min(1.0, s)), max(0.0, min(1.0, t)))


def compute_side_arc_fractions() -> List[float]:
    """Compute cumulative arc-length fractions in [0, 1] for side profile vertices."""
    pts = RIGHT_HALF_PROFILE[SIDE_START_IDX : SIDE_END_IDX + 1]
    dists = [0.0]
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dz = pts[i][1] - pts[i - 1][1]
        dists.append(dists[-1] + math.hypot(dx, dz))
    total = dists[-1] if dists[-1] > 0 else 1.0
    return [d / total for d in dists]


SIDE_ARC_FRACS = compute_side_arc_fractions()


def z_to_side_arc_t(z: float) -> float:
    """Interpolate side texture vertical coordinate t in [0, 1] from world Z."""
    pts = RIGHT_HALF_PROFILE[SIDE_START_IDX : SIDE_END_IDX + 1]
    if z <= pts[0][1]:
        return 0.0
    if z >= pts[-1][1]:
        return 1.0
    for i in range(1, len(pts)):
        z0 = pts[i - 1][1]
        z1 = pts[i][1]
        if z0 <= z <= z1:
            alpha = (z - z0) / max(1e-6, z1 - z0)
            return SIDE_ARC_FRACS[i - 1] + alpha * (SIDE_ARC_FRACS[i] - SIDE_ARC_FRACS[i - 1])
    return 1.0


def _smoothstep_scalar(a: float, b: float, x: float) -> float:
    u = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return u * u * (3.0 - 2.0 * u)


NOSE_SPAN = END_NOSE_START_Y - END_NOSE_TIP_Y  # 4.948 m
NOSE_LIP_EXT = 0.015  # Thin rounded lower chin edge reaching exact -13.598 at x = 0


def eval_nose_point(rx: float, rz: float, idx: int, u: float) -> Tuple[float, float, float]:
    """
    Smooth quarter-ellipse wide rectangular curved-plane nose coordinate (x, y, z).
    u = 0.0 -> constant carbody at Y = END_NOSE_START_Y (-8.65), slope 0 deg
    u = 1.0 -> wide rounded-top rectangular chin (~3.02 m wide, Z in [0.64, 0.68]), slope ~89 deg
    """
    u_c = max(0.0, min(1.0, u))
    theta = u_c * (math.pi * 0.5)
    st = math.sin(theta)
    ct = math.cos(theta)

    w_scale = 1.0 - 0.08 * (st ** 1.8)
    if idx >= 14:
        frac_r = rx / 1.320
        rx_eff = (1.320 + 0.08 * _smoothstep_scalar(0.15, 0.85, st)) * frac_r
    else:
        rx_eff = rx
    x = rx_eff * w_scale

    z_top = 0.68 + 3.32 * (ct ** 1.02)
    ct_bot = _smoothstep_scalar(0.08, 0.78, st)
    z_bot_u = 0.08 * (1.0 - ct_bot) + 0.64 * ct_bot

    if idx <= 4:
        z = rz * (1.0 - ct_bot) + 0.64 * ct_bot
    else:
        h_frac = (rz - 0.08) / (4.00 - 0.08)
        z = z_bot_u + (z_top - z_bot_u) * h_frac

    y_adv = st ** 0.96
    x_max_u = max(0.20, 1.64 * w_scale)
    bow = 0.26 * (st ** 1.3) * ((min(1.0, abs(x) / x_max_u)) ** 2.4)
    y = END_NOSE_START_Y - (NOSE_SPAN - NOSE_LIP_EXT) * y_adv + bow
    return (x, y, z)


def nose_bullnose_y(x: float) -> float:
    """Forwardmost chin spine Y(x), hitting exact -13.598 at x = 0."""
    x_max_tip = 1.64 * 0.92
    bow = 0.26 * ((min(1.0, abs(x) / x_max_tip)) ** 2.4)
    return END_NOSE_TIP_Y + bow


def nose_surface_y_approx(x: float, z: float) -> float:
    """Estimate curved nose visor surface Y for given (x, z) by sampling upper visor profiles."""
    abs_x = abs(x)
    best_y = END_NOSE_TIP_Y + 0.45
    best_d2 = 1e9
    for k in range(59):
        u = 0.40 + 0.01 * k
        for idx in range(14, len(RIGHT_HALF_PROFILE)):
            rx, rz, _ = RIGHT_HALF_PROFILE[idx]
            px, py, pz = eval_nose_point(rx, rz, idx, u)
            d2 = (px - abs_x) ** 2 + (pz - z) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_y = py
    return best_y


def build_chisel_station_contour(
    u_nose: float,
    inset_window_band: bool = False,
) -> List[Tuple[float, float, float, float, str]]:
    """
    Generate closed 3D contour (x, y, z, local_st, region_tag) along the 60-deg parabolic nose.
    u_nose = 0.0 -> constant carbody at Y = END_NOSE_START_Y (-8.65)
    u_nose = 1.0 -> wide horizontal rounded chin ring
    """
    u_c = max(0.0, min(1.0, u_nose))
    right_pts: List[Tuple[float, float, float, float, str]] = []
    for idx, (rx, rz, tag) in enumerate(RIGHT_HALF_PROFILE):
        x, y, z = eval_nose_point(rx, rz, idx, u_c)
        if inset_window_band and tag == "side" and Z_WINBAND_BOT <= rz <= Z_WINBAND_TOP:
            x -= 0.012 * max(0.0, 1.0 - u_c)

        if tag == "side":
            local_t = z_to_side_arc_t(z)
            right_pts.append((x, y, z, local_t, "side"))
        elif tag == "roof":
            roof_s = 0.5 + 0.5 * (rx / 1.320)
            right_pts.append((x, y, z, roof_s, "roof"))
        else:
            right_pts.append((x, y, z, 0.5, "underside"))

    full_pts: List[Tuple[float, float, float, float, str]] = []
    for x, y, z, st, tag in right_pts:
        side_tag = f"right_{tag}" if tag == "side" else tag
        full_pts.append((x, y, z, st, side_tag))

    for i in range(len(right_pts) - 2, 0, -1):
        x, y, z, st, tag = right_pts[i]
        if tag == "side":
            side_tag = "left_side"
        elif tag == "roof":
            side_tag = "roof"
            st = 1.0 - st
        else:
            side_tag = "underside"
        full_pts.append((-x, y, z, st, side_tag))

    return full_pts


def build_body_bevel_contour(y: float) -> List[Tuple[float, float, float, float, str]]:
    """Subtle molded end-frame bevel right before the recessed gangway bellows step."""
    right_pts: List[Tuple[float, float, float, float, str]] = []
    for idx, (rx, rz, tag) in enumerate(RIGHT_HALF_PROFILE):
        x = rx * 0.985
        z = rz + (2.05 - rz) * 0.025 if idx >= SIDE_START_IDX else rz
        if tag == "side":
            local_t = SIDE_ARC_FRACS[idx - SIDE_START_IDX]
            right_pts.append((x, y, z, local_t, "side"))
        elif tag == "roof":
            roof_s = 0.5 + 0.5 * (rx / 1.320)
            right_pts.append((x, y, z, roof_s, "roof"))
        else:
            right_pts.append((x, y, z, 0.5, "underside"))

    full_pts: List[Tuple[float, float, float, float, str]] = []
    for x, y_v, z, st, tag in right_pts:
        side_tag = f"right_{tag}" if tag == "side" else tag
        full_pts.append((x, y_v, z, st, side_tag))

    for i in range(len(right_pts) - 2, 0, -1):
        x, y_v, z, st, tag = right_pts[i]
        if tag == "side":
            side_tag = "left_side"
        elif tag == "roof":
            side_tag = "roof"
            st = 1.0 - st
        else:
            side_tag = "underside"
        full_pts.append((-x, y_v, z, st, side_tag))

    return full_pts


def build_gangway_bellows_contour(y: float) -> List[Tuple[float, float, float, float, str]]:
    """Recessed narrowed accordion bellows cross-section (2.48 m W, Z in [0.64, 3.74]) for curve clearance."""
    right_pts: List[Tuple[float, float, float, float, str]] = []
    for idx, (rx, rz, _tag) in enumerate(RIGHT_HALF_PROFILE):
        bx = rx * 0.756  # max 1.64 * 0.756 = 1.24 m half-width -> 2.48 m total width
        bz = max(0.64, min(3.74, 0.64 + (rz - 0.08) * (3.10 / 3.92)))
        right_pts.append((bx, y, bz, idx / 18.0, "bellows"))

    full_pts: List[Tuple[float, float, float, float, str]] = list(right_pts)
    for i in range(len(right_pts) - 2, 0, -1):
        bx, y_v, bz, st, _ = right_pts[i]
        full_pts.append((-bx, y_v, bz, st, "bellows"))
    return full_pts


def build_station_contour(
    y: float,
    is_end_car: bool,
    inset_window_band: bool = False,
) -> List[Tuple[float, float, float, float, str]]:
    """
    Generate closed cross-section contour around the constant-section carbody at station y.
    Returns list of (x, y, z, local_t_or_roof_s, region_tag).
    """
    right_pts: List[Tuple[float, float, float, float, str]] = []
    for idx, (rx, rz, tag) in enumerate(RIGHT_HALF_PROFILE):
        x = rx
        z = rz
        if inset_window_band and tag == "side" and Z_WINBAND_BOT <= rz <= Z_WINBAND_TOP:
            x -= 0.012

        if tag == "side":
            local_t = SIDE_ARC_FRACS[idx - SIDE_START_IDX]
            right_pts.append((x, y, z, local_t, "side"))
        elif tag == "roof":
            roof_s = 0.5 + 0.5 * (rx / 1.320)
            right_pts.append((x, y, z, roof_s, "roof"))
        else:
            right_pts.append((x, y, z, 0.5, "underside"))

    full_pts: List[Tuple[float, float, float, float, str]] = []
    for x, y_v, z, st, tag in right_pts:
        side_tag = f"right_{tag}" if tag == "side" else tag
        full_pts.append((x, y_v, z, st, side_tag))

    for i in range(len(right_pts) - 2, 0, -1):
        x, y_v, z, st, tag = right_pts[i]
        if tag == "side":
            side_tag = "left_side"
        elif tag == "roof":
            side_tag = "roof"
            st = 1.0 - st
        else:
            side_tag = "underside"
        full_pts.append((-x, y_v, z, st, side_tag))

    return full_pts


# EndCar longitudinal feature intervals (y_start, y_end, kind)
# Total length: [-13.598, +13.598]; body ends at +13.258 before rear bellows
END_CAR_SIDE_FEATURES: List[Tuple[float, float, str]] = [
    (-11.45, -8.65, "cab_window"),
    (-8.65, -7.50, "door"),  # front door directly beneath shark-fin antenna
    # 8 evenly spaced window/louver bays from -6.45 to +10.77
    (-6.45, -4.63, "window"),
    (-4.25, -2.43, "window"),
    (-2.05, -0.23, "window"),
    (0.15, 1.97, "window"),
    (2.35, 4.17, "louver"),
    (4.55, 6.37, "window"),
    (6.75, 8.57, "window"),
    (8.95, 10.77, "window"),
    (11.65, 12.80, "door"),
]

# MidCar longitudinal feature intervals (y_start, y_end, kind)
# Total length: [-12.384, +12.384]
MID_CAR_SIDE_FEATURES: List[Tuple[float, float, str]] = [
    (-11.82, -10.72, "door"),
    # 10 window-sized bays from -10.12 to +10.12 (1.70 m glass + 0.36 m mullion)
    (-10.12, -8.42, "window"),
    (-8.06, -6.36, "window"),
    (-6.00, -4.30, "window"),
    (-3.94, -2.24, "louver"),  # 4th bay: inline solid black louver equipment bay
    (-1.88, -0.18, "window"),
    (0.18, 1.88, "window"),
    (2.24, 3.94, "window"),
    (4.30, 6.00, "window"),
    (6.36, 8.06, "window"),
    (8.42, 10.12, "window"),
    (10.72, 11.82, "door"),
]
