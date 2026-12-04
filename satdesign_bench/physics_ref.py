"""Independent Analytical Aerospace Reference Verifiers (Zero Dependency on Any Evaluated Tool).

Primary textbook & standard sources:
  - Vallado, Fundamentals of Astrodynamics and Applications (4th ed.)
  - Wertz, Everett & Puschell, Space Mission Engineering: The New SMAD
  - Gilmore, Spacecraft Thermal Control Handbook Vol. I (2nd ed.)
  - ECSS-E-HB-31-01A Thermal Design Handbook
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .schema import PlacementBox

MU_EARTH_KM3_S2 = 398600.4418
R_EARTH_KM = 6378.137
J2_EARTH = 1.08262668e-3
OMEGA_SUN_RAD_S = 2.0 * math.pi / (365.242199 * 86400.0)
SIGMA_SB = 5.670374419e-8


def ref_sso_inclination_deg(altitude_km: float, ecc: float = 0.0) -> float:
    """Analytical J2 Sun-Synchronous inclination (Vallado Eq. 11-11)."""
    a = R_EARTH_KM + altitude_km
    n = math.sqrt(MU_EARTH_KM3_S2 / (a ** 3))
    p = a * (1.0 - ecc * ecc)
    cos_i = -2.0 * OMEGA_SUN_RAD_S * (p ** 2) / (3.0 * n * J2_EARTH * (R_EARTH_KM ** 2))
    cos_i = max(-1.0, min(1.0, cos_i))
    return math.degrees(math.acos(cos_i))


def ref_orbit_period_min(altitude_km: float) -> float:
    """Keplerian circular orbit period in minutes."""
    a = R_EARTH_KM + altitude_km
    return (2.0 * math.pi * math.sqrt((a ** 3) / MU_EARTH_KM3_S2)) / 60.0


def ref_max_eclipse_fraction(altitude_km: float, beta_deg: float = 0.0) -> float:
    """Cylindrical-shadow eclipse fraction at orbital beta angle (SMAD Ch. 9)."""
    a = R_EARTH_KM + altitude_km
    rho = math.asin(min(1.0, R_EARTH_KM / a))
    beta = math.radians(abs(beta_deg))
    if beta >= rho:
        return 0.0
    cos_arg = math.sqrt(max(0.0, 1.0 - (R_EARTH_KM / a) ** 2)) / max(1e-9, math.cos(beta))
    cos_arg = max(-1.0, min(1.0, cos_arg))
    return math.acos(cos_arg) / math.pi


def ref_beta_angle_from_ltan_deg(ltan_hours: float, solar_declination_deg: float = 0.0) -> float:
    """Approximate SSO beta angle from LTAN at equinox/solstice."""
    hour_offset = abs(((ltan_hours - 12.0 + 12.0) % 24.0) - 12.0)
    beta_eq = min(90.0, abs(hour_offset) * 15.0)
    return min(90.0, abs(beta_eq - abs(solar_declination_deg) * 0.5))


def ref_solar_wing_equilibrium_c(
    solar_flux_wm2: float = 1414.0,
    earth_ir_wm2: float = 258.0,
    albedo_frac: float = 0.30,
    alpha_s: float = 0.90,
    cell_eff: float = 0.27,
    eps_front: float = 0.85,
    eps_back: float = 0.82,
    view_earth: float = 0.30,
) -> Tuple[float, float]:
    """Gilmore Ch. 2 two-sided deployable GaAs solar wing steady-state hot/cold bounds (deg C)."""
    alpha_eff = max(0.1, alpha_s - cell_eff)
    q_hot = (
        alpha_eff * solar_flux_wm2
        + alpha_s * solar_flux_wm2 * albedo_frac * view_earth
        + (eps_front + eps_back) * 0.5 * earth_ir_wm2 * view_earth
    )
    t_hot_k = (q_hot / (SIGMA_SB * (eps_front + eps_back))) ** 0.25

    q_cold = (eps_front + eps_back) * 0.5 * 218.0 * view_earth
    t_cold_k = (max(1.0, q_cold) / (SIGMA_SB * (eps_front + eps_back))) ** 0.25
    return (t_hot_k - 273.15, t_cold_k - 273.15)


def verify_aabb_overlap_cm3(placements: List[PlacementBox]) -> Tuple[float, List[Tuple[str, str, float]]]:
    """Independent 3D AABB intersection check across internal components (returns total cm^3)."""
    internal = [p for p in placements if not p.external]
    total_m3 = 0.0
    pairs: List[Tuple[str, str, float]] = []
    for i in range(len(internal)):
        a = internal[i]
        ax0, ax1 = a.center_m[0] - a.dimensions_m[0] / 2.0, a.center_m[0] + a.dimensions_m[0] / 2.0
        ay0, ay1 = a.center_m[1] - a.dimensions_m[1] / 2.0, a.center_m[1] + a.dimensions_m[1] / 2.0
        az0, az1 = a.center_m[2] - a.dimensions_m[2] / 2.0, a.center_m[2] + a.dimensions_m[2] / 2.0
        for j in range(i + 1, len(internal)):
            b = internal[j]
            bx0, bx1 = b.center_m[0] - b.dimensions_m[0] / 2.0, b.center_m[0] + b.dimensions_m[0] / 2.0
            by0, by1 = b.center_m[1] - b.dimensions_m[1] / 2.0, b.center_m[1] + b.dimensions_m[1] / 2.0
            bz0, bz1 = b.center_m[2] - b.dimensions_m[2] / 2.0, b.center_m[2] + b.dimensions_m[2] / 2.0
            ox = max(0.0, min(ax1, bx1) - max(ax0, bx0))
            oy = max(0.0, min(ay1, by1) - max(ay0, by0))
            oz = max(0.0, min(az1, bz1) - max(az0, bz0))
            vol = ox * oy * oz
            if vol > 1e-9:
                total_m3 += vol
                pairs.append((a.id, b.id, round(vol * 1e6, 3)))
    return (round(total_m3 * 1e6, 4), pairs)


def verify_com_offset_mm(placements: List[PlacementBox]) -> float:
    """Independent Center-of-Mass radial offset from geometric origin (mm)."""
    total_m = sum(max(0.0, p.mass_kg) for p in placements)
    if total_m <= 1e-9:
        return 0.0
    cx = sum(p.mass_kg * p.center_m[0] for p in placements) / total_m
    cy = sum(p.mass_kg * p.center_m[1] for p in placements) / total_m
    cz = sum(p.mass_kg * p.center_m[2] for p in placements) / total_m
    return round(math.sqrt(cx * cx + cy * cy + cz * cz) * 1000.0, 2)


def compute_regression_stats(truths: List[float], preds: List[float], tolerance_pct: float = 20.0) -> Dict[str, float]:
    """Compute MAPE, Median APE, Bias %, R^2, and ±tolerance calibration coverage."""
    if not truths:
        return {
            "count": 0,
            "mape_pct": 0.0,
            "median_ape_pct": 0.0,
            "mean_signed_err_pct": 0.0,
            "r2": 0.0,
            "coverage_pct": 0.0,
        }
    apes = [abs(p - t) / max(1e-9, abs(t)) * 100.0 for t, p in zip(truths, preds)]
    signed = [(p - t) / max(1e-9, abs(t)) * 100.0 for t, p in zip(truths, preds)]
    sorted_apes = sorted(apes)
    n = len(apes)
    med = sorted_apes[n // 2] if n % 2 == 1 else 0.5 * (sorted_apes[n // 2 - 1] + sorted_apes[n // 2])
    mean_t = sum(truths) / n
    ss_tot = sum((t - mean_t) ** 2 for t in truths)
    ss_res = sum((t - p) ** 2 for t, p in zip(truths, preds))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-9 else 0.0
    covered = sum(1 for e in apes if e <= tolerance_pct)
    return {
        "count": n,
        "mape_pct": round(sum(apes) / n, 2),
        "median_ape_pct": round(med, 2),
        "mean_signed_err_pct": round(sum(signed) / n, 2),
        "r2": round(r2, 4),
        "coverage_pct": round(covered / n * 100.0, 1),
    }
