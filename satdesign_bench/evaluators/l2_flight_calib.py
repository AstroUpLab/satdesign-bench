"""Tier L2: Real-Flight Calibration & Held-Out Generalization Evaluator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ..adapters.base import SpacecraftDesignerAdapter
from ..physics_ref import compute_regression_stats
from ..schema import MissionSpec


def run_l2_flight_calibration(
    adapter: SpacecraftDesignerAdapter,
    dataset_path: Path,
    tolerance_pct: float = 20.0,
) -> Dict[str, Any]:
    """Run blind calibration across real flight spacecraft with strict temporal dev/held_out reporting."""
    cfg = json.loads(dataset_path.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []

    for item in cfg["missions"]:
        spec = MissionSpec.from_dict(item["mission"])
        out = adapter.design(spec)
        truth = item["truth"]

        wt_true = float(truth["wet_mass_kg"])
        wt_pred = float(out.wet_mass_kg)
        wt_err_pct = (wt_pred - wt_true) / wt_true * 100.0

        dry_true = truth.get("dry_mass_kg")
        dry_err_pct = ((out.dry_mass_kg - float(dry_true)) / float(dry_true) * 100.0) if dry_true is not None else None

        pwr_true = truth.get("avg_power_w")
        pwr_err_pct = ((out.orbit_avg_power_w - float(pwr_true)) / float(pwr_true) * 100.0) if pwr_true is not None else None

        rows.append(
            {
                "id": item["id"],
                "cospar_id": item.get("cospar_id"),
                "launch_year": item.get("launch_year"),
                "country": item.get("country"),
                "name": item["name"],
                "split": item["split"],
                "mass_class": item["mass_class"],
                "mission_type": spec.mission_type,
                "source": item["source"],
                "truth_wet_mass_kg": wt_true,
                "pred_wet_mass_kg": round(wt_pred, 2),
                "wet_mass_err_pct": round(wt_err_pct, 2),
                "within_tolerance": abs(wt_err_pct) <= tolerance_pct,
                "truth_dry_mass_kg": dry_true,
                "pred_dry_mass_kg": round(out.dry_mass_kg, 2),
                "dry_mass_err_pct": round(dry_err_pct, 2) if dry_err_pct is not None else None,
                "truth_avg_power_w": pwr_true,
                "pred_avg_power_w": round(out.orbit_avg_power_w, 1),
                "avg_power_err_pct": round(pwr_err_pct, 2) if pwr_err_pct is not None else None,
                "solve_time_ms": out.solve_time_ms,
            }
        )

    def _slice_stats(subset: List[Dict[str, Any]]) -> Dict[str, Any]:
        wet = compute_regression_stats(
            [r["truth_wet_mass_kg"] for r in subset],
            [r["pred_wet_mass_kg"] for r in subset],
            tolerance_pct=tolerance_pct,
        )
        dry_rows = [r for r in subset if r["truth_dry_mass_kg"] is not None]
        dry = compute_regression_stats(
            [float(r["truth_dry_mass_kg"]) for r in dry_rows],
            [float(r["pred_dry_mass_kg"]) for r in dry_rows],
            tolerance_pct=tolerance_pct,
        )
        pwr_rows = [r for r in subset if r["truth_avg_power_w"] is not None]
        pwr = compute_regression_stats(
            [float(r["truth_avg_power_w"]) for r in pwr_rows],
            [float(r["pred_avg_power_w"]) for r in pwr_rows],
            tolerance_pct=25.0,
        )
        return {"wet_mass": wet, "dry_mass": dry, "avg_power": pwr}

    held_out_micro = [r for r in rows if r["split"] == "held_out" and r["mass_class"] == "microsat_30_250kg"]
    dev_micro = [r for r in rows if r["split"] == "dev" and r["mass_class"] == "microsat_30_250kg"]
    held_out_small = [r for r in rows if r["split"] == "held_out" and r["mass_class"] == "smallsat_250_500kg"]
    held_out_cube = [r for r in rows if r["split"] == "held_out" and r["mass_class"] == "cubesat_lt20kg"]
    held_out_micro_eo = [r for r in held_out_micro if r["mission_type"] == "eo_optical"]
    held_out_micro_sar = [r for r in held_out_micro if r["mission_type"] == "sar"]
    held_out_micro_comms = [r for r in held_out_micro if r["mission_type"] == "comms"]
    held_out_all = [r for r in rows if r["split"] == "held_out"]

    ho_micro_stats = _slice_stats(held_out_micro)
    # Primary L2 score: calibrated against held_out_microsat MAPE (0% MAPE -> 100 pts, 50% MAPE -> 0 pts)
    ho_mape = ho_micro_stats["wet_mass"]["mape_pct"]
    score_pct = round(max(0.0, min(100.0, 100.0 - 2.0 * ho_mape)), 1)

    return {
        "tier": "L2_FLIGHT_CALIBRATION",
        "dataset_version": cfg.get("version", "0.2.0"),
        "total_missions": len(rows),
        "tolerance_pct": tolerance_pct,
        "score_pct": score_pct,
        "primary_slice": "held_out_microsat_30_250kg",
        "slices": {
            "held_out_microsat_30_250kg": ho_micro_stats,
            "dev_microsat_30_250kg": _slice_stats(dev_micro),
            "held_out_microsat_eo_optical": _slice_stats(held_out_micro_eo),
            "held_out_microsat_sar": _slice_stats(held_out_micro_sar),
            "held_out_microsat_comms": _slice_stats(held_out_micro_comms),
            "held_out_smallsat_250_500kg": _slice_stats(held_out_small),
            "held_out_cubesat_lt20kg": _slice_stats(held_out_cube),
            "held_out_all_scales": _slice_stats(held_out_all),
            "all_missions": _slice_stats(rows),
        },
        "missions": rows,
    }
