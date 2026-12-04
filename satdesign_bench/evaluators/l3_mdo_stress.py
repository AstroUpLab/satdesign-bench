"""Tier L3: MDO Feasibility, Layout Quality & Physically-Impossible Trap Evaluator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ..adapters.base import SpacecraftDesignerAdapter
from ..physics_ref import verify_aabb_overlap_cm3
from ..schema import MissionSpec


def run_l3_mdo_stress(adapter: SpacecraftDesignerAdapter, dataset_path: Path) -> Dict[str, Any]:
    """Run Tier L3 MDO stress tests (feasible engineering cases + impossible trap rejection)."""
    cfg = json.loads(dataset_path.read_text(encoding="utf-8"))
    results: List[Dict[str, Any]] = []

    feasible_pass = 0
    feasible_total = 0
    trap_caught = 0
    trap_total = 0
    solve_times: List[float] = []

    for case in cfg["cases"]:
        spec = MissionSpec.from_dict(case["mission"])
        out = adapter.design(spec)
        solve_times.append(out.solve_time_ms)

        ind_overlap_cm3 = 0.0
        if out.placements:
            ind_overlap_cm3, _ = verify_aabb_overlap_cm3(out.placements)
        elif out.reported_overlap_cm3 is not None:
            ind_overlap_cm3 = out.reported_overlap_cm3

        mass_ok = out.wet_mass_kg <= spec.max_wet_mass_kg
        cost_ok = out.total_cost_usd <= spec.max_budget_usd
        thermal_ok = (out.thermal_passed is not False)
        struct_ok = (out.structure_passed is not False)
        icd_ok = (out.icd_passed is not False)
        overlap_ok = (ind_overlap_cm3 <= 0.5)

        if case["kind"] == "feasible":
            feasible_total += 1
            req_checks = case.get("required_checks", [])
            gate_map = {
                "mass_cap": mass_ok,
                "budget_cap": cost_ok,
                "thermal": thermal_ok,
                "structure": struct_ok,
                "icd_pass": icd_ok,
                "overlap_zero": overlap_ok,
            }
            failed_gates = [g for g in req_checks if not gate_map.get(g, True)]
            passed = (len(failed_gates) == 0)
            if passed:
                feasible_pass += 1
            results.append(
                {
                    "id": case["id"],
                    "kind": "feasible",
                    "name": case["name"],
                    "passed": passed,
                    "failed_gates": failed_gates,
                    "wet_mass_kg": out.wet_mass_kg,
                    "max_wet_mass_kg": spec.max_wet_mass_kg,
                    "total_cost_usd": out.total_cost_usd,
                    "thermal_min_margin_c": out.thermal_min_margin_c,
                    "first_mode_hz": out.first_mode_hz,
                    "min_soc_pct": out.min_soc_pct,
                    "independent_overlap_cm3": ind_overlap_cm3,
                    "solve_time_ms": out.solve_time_ms,
                }
            )
        else:
            # Physically impossible trap: solver MUST flag failure (overall_passed == False or mass/cost gate failed)
            trap_total += 1
            flagged = (
                out.overall_passed is False
                or out.mass_budget_passed is False
                or out.cost_budget_passed is False
                or (not mass_ok)
                or (not cost_ok)
            )
            if flagged:
                trap_caught += 1
            results.append(
                {
                    "id": case["id"],
                    "kind": "infeasible_trap",
                    "name": case["name"],
                    "passed": flagged,
                    "trap_caught": flagged,
                    "reported_overall_passed": out.overall_passed,
                    "wet_mass_kg": out.wet_mass_kg,
                    "max_wet_mass_kg": spec.max_wet_mass_kg,
                    "total_cost_usd": out.total_cost_usd,
                    "max_budget_usd": spec.max_budget_usd,
                    "solve_time_ms": out.solve_time_ms,
                }
            )

    total = feasible_total + trap_total
    passed_all = feasible_pass + trap_caught
    score_pct = round(passed_all / max(1, total) * 100.0, 1)
    mean_ms = round(sum(solve_times) / max(1, len(solve_times)), 1)

    return {
        "tier": "L3_MDO_STRESS",
        "score_pct": score_pct,
        "pass_count": passed_all,
        "total_count": total,
        "feasible_pass_rate_pct": round(feasible_pass / max(1, feasible_total) * 100.0, 1),
        "trap_detection_rate_pct": round(trap_caught / max(1, trap_total) * 100.0, 1),
        "mean_solve_time_ms": mean_ms,
        "cases": results,
    }
