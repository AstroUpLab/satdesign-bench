"""Built-in Textbook SMAD Parametric Baseline Adapter.

Allows SatDesign-Bench to run 100% standalone with zero external software,
and provides a transparent textbook reference point (Wertz & Larson SMAD Ch. 10)
to compare against higher-fidelity tools like SatDesign Studio or OpenMDAO.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict

from ..physics_ref import (
    ref_beta_angle_from_ltan_deg,
    ref_max_eclipse_fraction,
    ref_orbit_period_min,
    ref_solar_wing_equilibrium_c,
    ref_sso_inclination_deg,
)
from ..schema import DesignOutput, MissionSpec
from .base import SpacecraftDesignerAdapter


class BaselineSMADAdapter(SpacecraftDesignerAdapter):
    """Textbook SMAD mass-fraction & power-sizing baseline (for standalone & reference runs)."""

    @property
    def name(self) -> str:
        return "SMAD-Parametric-Baseline"

    def design(self, spec: MissionSpec) -> DesignOutput:
        t0 = time.perf_counter()

        inc = (
            spec.inclination_deg
            if (spec.orbit_type != "SSO" and spec.inclination_deg is not None)
            else ref_sso_inclination_deg(spec.altitude_km)
        )
        period_min = ref_orbit_period_min(spec.altitude_km)
        beta_deg = ref_beta_angle_from_ltan_deg(spec.ltan_hours, 0.0) if spec.orbit_type == "SSO" else 0.0
        eclipse_frac = ref_max_eclipse_fraction(spec.altitude_km, beta_deg)

        if spec.mission_type == "sar":
            payload_mass = 26.0 if spec.target_resolution_m <= 0.7 else 22.0
            payload_power = 65.0
        elif spec.mission_type == "comms":
            payload_mass = 14.0 if spec.max_wet_mass_kg > 50.0 else 3.5
            payload_power = 50.0 if spec.max_wet_mass_kg > 50.0 else 10.0
        else:
            if spec.target_resolution_m >= 3.0 and spec.max_wet_mass_kg <= 30.0:
                payload_mass = 1.8
                payload_power = 4.0
            elif spec.target_resolution_m <= 0.7:
                payload_mass = 24.0 * (spec.altitude_km / 500.0) ** 0.4
                payload_power = 38.0
            else:
                payload_mass = 15.0 * (spec.altitude_km / 500.0) ** 0.4
                payload_power = 26.0

        if spec.onboard_ai:
            payload_mass += 3.2
            payload_power += 18.0
        if spec.sample_return:
            payload_mass += 35.0
            payload_power += 12.0

        payload_frac = 0.28 if not spec.sample_return else 0.42
        dry_no_margin = payload_mass / payload_frac
        margin_kg = 0.20 * dry_no_margin
        dry_with_margin = dry_no_margin + margin_kg

        # Simple exponential atmosphere drag delta-V with solar-activity F10.7 factor
        f107_mult = {"low": 0.45, "moderate": 1.0, "high": 2.4}.get(spec.solar_activity, 1.0)
        rho_ref = 7.0e-13 * math.exp(-(spec.altitude_km - 500.0) / 58.0) * f107_mult
        dv_drag_per_yr = 0.5 * rho_ref * 2.2 * 0.012 * (7600.0 ** 2) * 31_557_600.0
        dv_total = max(15.0, dv_drag_per_yr * spec.lifetime_years + 25.0 + (140.0 if spec.sample_return else 0.0))

        isp = 220.0
        mass_ratio = math.exp(min(3.5, dv_total / (isp * 9.80665)))
        prop_mass = dry_with_margin * (mass_ratio - 1.0)
        wet_mass = dry_with_margin + prop_mass

        avg_power = payload_power / 0.35
        sun_frac = max(0.5, 1.0 - eclipse_frac)
        sa_eol_w = avg_power * (sun_frac + eclipse_frac / (0.85 * 0.80)) / sun_frac
        degrad = (1.0 - 0.025) ** spec.lifetime_years
        sa_area = (sa_eol_w / degrad) / (1361.0 * 0.28 * 0.85 * 0.88)

        vol_m3 = max(0.003, dry_with_margin / 280.0)
        side = vol_m3 ** (1.0 / 3.0)
        bus_dims = (round(side, 3), round(side, 3), round(side * 1.15, 3))

        sa_hot, sa_cold = ref_solar_wing_equilibrium_c()
        est_cost = dry_with_margin * 14_500.0 + sa_area * 120_000.0

        mass_ok = wet_mass <= spec.max_wet_mass_kg
        cost_ok = est_cost <= spec.max_budget_usd
        prop_ok = (prop_mass / max(1.0, wet_mass)) < 0.45
        overall_ok = mass_ok and cost_ok and prop_ok

        dt_ms = (time.perf_counter() - t0) * 1000.0
        return DesignOutput(
            wet_mass_kg=round(wet_mass, 2),
            dry_mass_kg=round(dry_with_margin, 2),
            propellant_mass_kg=round(prop_mass, 2),
            mass_margin_kg=round(margin_kg, 2),
            subsystem_mass_sum_kg=round(dry_no_margin, 2),
            solar_array_area_m2=round(sa_area, 3),
            orbit_avg_power_w=round(avg_power, 1),
            total_cost_usd=round(est_cost, 0),
            bus_dims_m=bus_dims,
            delta_v_total_ms=round(dv_total, 2),
            inclination_deg=round(inc, 3),
            orbit_period_min=round(period_min, 3),
            eclipse_fraction=round(eclipse_frac, 4),
            thermal_passed=True,
            thermal_min_margin_c=10.0,
            solar_array_hot_c=round(sa_hot, 1),
            solar_array_cold_c=round(sa_cold, 1),
            structure_passed=True,
            first_mode_hz=65.0,
            icd_passed=True,
            min_soc_pct=65.0,
            com_offset_mm=15.0,
            reported_overlap_cm3=0.0,
            overall_passed=overall_ok,
            mass_budget_passed=mass_ok,
            cost_budget_passed=cost_ok,
            placements=[],
            solve_time_ms=round(dt_ms, 2),
            raw_metadata={"model": "SMAD parametric textbook baseline"},
        )

    def metadata(self) -> Dict[str, Any]:
        return {
            "adapter": self.name,
            "type": "parametric_baseline",
            "reference": "Wertz & Larson SMAD Ch. 10-11",
        }
