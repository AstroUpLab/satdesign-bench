"""Local Checkout Coupling Adapter for SatDesign Studio (Fast Offline CI Coupling).

Dynamically loads a local SatDesign Studio repository via `--studio-path`
without adding any hard package dependency or modifying SatDesign Studio's code.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from ..schema import DesignOutput, MissionSpec, PlacementBox
from .base import SpacecraftDesignerAdapter


class SatDesignLocalAdapter(SpacecraftDesignerAdapter):
    """Couples to a local SatDesign Studio checkout directly in-process."""

    def __init__(self, studio_path: str) -> None:
        self.studio_path = str(Path(studio_path).expanduser().resolve())
        if not Path(self.studio_path).is_dir():
            raise FileNotFoundError(f"SatDesign Studio path not found: {self.studio_path}")
        if self.studio_path not in sys.path:
            sys.path.insert(0, self.studio_path)

        from satdesign.catalog import COTSCatalog
        from satdesign.icd import audit_icd_compatibility
        from satdesign.pipeline import run_design_pipeline
        from satdesign.schema import MissionRequirements
        from satdesign.solvers.struct_fem import solve_structural_fem
        from satdesign.timeline import simulate_mission_timeline

        self._catalog = COTSCatalog()
        self._run_pipeline = run_design_pipeline
        self._MissionRequirements = MissionRequirements
        self._audit_icd = audit_icd_compatibility
        self._solve_fem = solve_structural_fem
        self._sim_timeline = simulate_mission_timeline

    @property
    def name(self) -> str:
        return "SatDesign-Studio-Local"

    def design(self, spec: MissionSpec) -> DesignOutput:
        t0 = time.perf_counter()
        req = self._MissionRequirements.from_dict(spec.to_dict())
        res = self._run_pipeline(requirements=req, catalog=self._catalog, seed=42)
        rec = res.recommended_layout
        b = res.budgets
        orb = res.orbit
        th = rec.thermal_report
        icd = self._audit_icd(res.selected_components)
        fem = self._solve_fem(res, rec)
        tl = self._sim_timeline(res, rec)
        dt_ms = (time.perf_counter() - t0) * 1000.0

        placements: List[PlacementBox] = []
        for p in rec.placements:
            is_ext = p.spec.subsystem in ("return_capsule",) or p.spec.mount_face in ("external", "deployable")
            placements.append(
                PlacementBox(
                    id=p.spec.id,
                    subsystem=p.spec.subsystem,
                    mass_kg=float(p.spec.mass_kg),
                    center_m=tuple(float(v) for v in p.center_m),
                    dimensions_m=tuple(float(v) for v in p.effective_dims),
                    external=is_ext,
                )
            )

        sub_sum = (
            b.cots_equipment_mass_kg
            + b.structure_mass_kg
            + b.thermal_hardware_mass_kg
            + b.harness_mass_kg
            + b.solar_array_mass_kg
        )
        return DesignOutput(
            wet_mass_kg=float(b.wet_mass_kg),
            dry_mass_kg=float(b.dry_mass_with_margin_kg),
            propellant_mass_kg=float(b.propellant_mass_kg),
            mass_margin_kg=round(b.dry_mass_with_margin_kg - b.dry_mass_no_margin_kg, 3),
            subsystem_mass_sum_kg=round(sub_sum, 3),
            solar_array_area_m2=float(b.solar_array_area_m2),
            orbit_avg_power_w=float(b.orbit_avg_power_w),
            total_cost_usd=float(b.total_satellite_cost_usd),
            bus_dims_m=tuple(float(v) for v in b.bus_dims_m),
            delta_v_total_ms=float(b.total_delta_v_m_s),
            inclination_deg=float(orb.inclination_deg),
            orbit_period_min=float(orb.period_min),
            eclipse_fraction=float(orb.eclipse_fraction),
            thermal_passed=bool(th.verification_gate_passed),
            thermal_min_margin_c=float(th.min_margin_c),
            solar_array_hot_c=float(th.solar_array_hot_c),
            solar_array_cold_c=float(th.solar_array_cold_c),
            structure_passed=bool(fem["passed"]),
            first_mode_hz=float(fem["f1_governing_hz"]),
            icd_passed=bool(icd["passed"]),
            min_soc_pct=float(tl["min_soc_pct"]),
            com_offset_mm=float(rec.com_offset_mm),
            reported_overlap_cm3=float(rec.overlap_volume_cm3),
            overall_passed=bool(res.overall_passed and fem["passed"] and icd["passed"]),
            mass_budget_passed=bool(b.mass_pass),
            cost_budget_passed=bool(b.budget_pass),
            placements=placements,
            solve_time_ms=round(dt_ms, 2),
            raw_metadata={"design_id": res.design_id, "warnings": list(res.warnings)},
        )

    def metadata(self) -> Dict[str, Any]:
        return {"adapter": self.name, "coupling": "local_checkout", "studio_path": self.studio_path}
