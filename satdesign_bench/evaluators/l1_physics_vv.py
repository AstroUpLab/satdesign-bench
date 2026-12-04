"""Tier L1: Independent Physics V&V & Conservation Evaluator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ..adapters.base import SpacecraftDesignerAdapter
from ..physics_ref import (
    ref_beta_angle_from_ltan_deg,
    ref_max_eclipse_fraction,
    ref_orbit_period_min,
    ref_sso_inclination_deg,
    verify_aabb_overlap_cm3,
    verify_com_offset_mm,
)
from ..schema import MissionSpec


def run_l1_physics_vv(adapter: SpacecraftDesignerAdapter, dataset_path: Path) -> Dict[str, Any]:
    """Run Tier L1 analytical V&V, monotonicity, radiative bounds, and conservation checks."""
    cfg = json.loads(dataset_path.read_text(encoding="utf-8"))
    checks: List[Dict[str, Any]] = []

    # 1. Orbital mechanics analytical V&V
    first_design = None
    for case in cfg["orbit_vv_cases"]:
        spec = MissionSpec.from_dict(case["mission"])
        out = adapter.design(spec)
        if first_design is None:
            first_design = out
        tol = case["tolerances"]

        ref_inc = spec.inclination_deg if (spec.orbit_type != "SSO" and spec.inclination_deg is not None) else ref_sso_inclination_deg(spec.altitude_km)
        ref_per = ref_orbit_period_min(spec.altitude_km)
        # Note: worst-case cylindrical eclipse at beta=0 or LTAN-adjusted beta
        ref_ecl_max = ref_max_eclipse_fraction(spec.altitude_km, 0.0)
        beta_ltan = ref_beta_angle_from_ltan_deg(spec.ltan_hours, 0.0) if spec.orbit_type == "SSO" else 0.0
        ref_ecl_ltan = ref_max_eclipse_fraction(spec.altitude_km, beta_ltan)

        inc_err = abs((out.inclination_deg or 0.0) - ref_inc) if out.inclination_deg is not None else 999.0
        per_err_pct = abs((out.orbit_period_min or 0.0) - ref_per) / ref_per * 100.0 if out.orbit_period_min is not None else 999.0
        # Accept either worst-case (beta=0) or LTAN-specific eclipse convention within tolerance
        if out.eclipse_fraction is not None:
            ecl_err = min(abs(out.eclipse_fraction - ref_ecl_max), abs(out.eclipse_fraction - ref_ecl_ltan))
        else:
            ecl_err = 999.0

        passed = (
            inc_err <= tol["inclination_deg_abs"]
            and per_err_pct <= tol["period_min_rel_pct"]
            and ecl_err <= tol["eclipse_fraction_abs"]
        )
        checks.append(
            {
                "id": case["id"],
                "name": case["name"],
                "passed": passed,
                "metrics": {
                    "inc_pred_deg": out.inclination_deg,
                    "inc_ref_deg": round(ref_inc, 3),
                    "inc_abs_err_deg": round(inc_err, 4),
                    "period_pred_min": out.orbit_period_min,
                    "period_ref_min": round(ref_per, 3),
                    "period_rel_err_pct": round(per_err_pct, 4),
                    "eclipse_pred": out.eclipse_fraction,
                    "eclipse_ref_range": [round(min(ref_ecl_ltan, ref_ecl_max), 4), round(max(ref_ecl_ltan, ref_ecl_max), 4)],
                    "eclipse_abs_err": round(ecl_err, 4),
                },
            }
        )

    # 2. Solar-cycle F10.7 atmospheric drag monotonicity
    mono = cfg["solar_cycle_monotonicity_pair"]
    dvs: Dict[str, float] = {}
    for lvl in ("low", "moderate", "high"):
        m = dict(mono["base_mission"])
        m["solar_activity"] = lvl
        out = adapter.design(MissionSpec.from_dict(m))
        dvs[lvl] = out.delta_v_total_ms
    ratio = dvs["high"] / max(1e-6, dvs["low"])
    mono_pass = (dvs["low"] < dvs["moderate"] < dvs["high"]) and (ratio >= mono["min_high_to_low_dv_ratio"])
    checks.append(
        {
            "id": mono["id"],
            "name": mono["name"],
            "passed": mono_pass,
            "metrics": {
                "dv_low_ms": round(dvs["low"], 2),
                "dv_moderate_ms": round(dvs["moderate"], 2),
                "dv_high_ms": round(dvs["high"], 2),
                "high_to_low_ratio": round(ratio, 3),
            },
        }
    )

    # 3. Gilmore two-sided solar wing radiative equilibrium bounds
    sa_cfg = cfg["thermal_solar_wing_bounds"]
    sa_hot = first_design.solar_array_hot_c if first_design else None
    sa_cold = first_design.solar_array_cold_c if first_design else None
    lo_h, hi_h = sa_cfg["expected_hot_c_range"]
    lo_c, hi_c = sa_cfg["expected_cold_c_range"]
    sa_pass = (
        sa_hot is not None
        and sa_cold is not None
        and (lo_h <= sa_hot <= hi_h)
        and (lo_c <= sa_cold <= hi_c)
    )
    checks.append(
        {
            "id": sa_cfg["id"],
            "name": sa_cfg["name"],
            "passed": sa_pass,
            "metrics": {
                "solar_array_hot_c": sa_hot,
                "expected_hot_c_range": [lo_h, hi_h],
                "solar_array_cold_c": sa_cold,
                "expected_cold_c_range": [lo_c, hi_c],
            },
        }
    )

    # 4. Mass conservation & independent 3D AABB geometry verification
    cons_cfg = cfg["geometry_and_mass_conservation"]
    d = first_design
    wet_recon = (d.dry_mass_kg + d.propellant_mass_kg) if d else 0.0
    wet_err_pct = abs(wet_recon - d.wet_mass_kg) / max(1e-6, d.wet_mass_kg) * 100.0 if d else 999.0
    dry_err_pct = 0.0
    if d and d.subsystem_mass_sum_kg is not None:
        dry_recon = d.subsystem_mass_sum_kg + d.mass_margin_kg
        dry_err_pct = abs(dry_recon - d.dry_mass_kg) / max(1e-6, d.dry_mass_kg) * 100.0

    ind_overlap = None
    ind_com = None
    com_disc = None
    geom_ok = True
    if d and d.placements:
        ind_overlap, _ = verify_aabb_overlap_cm3(d.placements)
        ind_com = verify_com_offset_mm(d.placements)
        if ind_overlap > cons_cfg["max_overlap_volume_cm3"]:
            geom_ok = False
        if d.com_offset_mm is not None:
            # Adding symmetric bus structure centered at origin reduces CoM offset relative to COTS-only boxes,
            # so reported CoM must be non-negative and physically bounded (<= COTS CoM + 20 mm tolerance).
            com_disc = round(d.com_offset_mm - ind_com, 2)
            if d.com_offset_mm < 0.0 or d.com_offset_mm > ind_com + 20.0:
                geom_ok = False

    cons_pass = (
        wet_err_pct <= cons_cfg["max_mass_sum_error_pct"]
        and dry_err_pct <= cons_cfg["max_mass_sum_error_pct"]
        and geom_ok
    )
    checks.append(
        {
            "id": cons_cfg["id"],
            "name": cons_cfg["name"],
            "passed": cons_pass,
            "metrics": {
                "wet_mass_conservation_err_pct": round(wet_err_pct, 4),
                "dry_mass_conservation_err_pct": round(dry_err_pct, 4),
                "placements_audited": len(d.placements) if d else 0,
                "independent_overlap_cm3": ind_overlap,
                "independent_cots_com_mm": ind_com,
                "reported_com_mm": d.com_offset_mm if d else None,
            },
        }
    )

    pass_count = sum(1 for c in checks if c["passed"])
    score_pct = round(pass_count / max(1, len(checks)) * 100.0, 1)
    return {
        "tier": "L1_PHYSICS_VV",
        "score_pct": score_pct,
        "pass_count": pass_count,
        "total_count": len(checks),
        "checks": checks,
    }
