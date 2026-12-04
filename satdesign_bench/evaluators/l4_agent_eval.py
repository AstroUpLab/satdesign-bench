"""Tier L4: Agentic Co-Design & Anti-Hallucination Evaluator.

Evaluates LLM/Agent spacecraft co-designers backed by a deterministic physics
verifier across 4 competencies:
  1. Clarification (asks missing mission slots instead of fabricating)
  2. Constraint Repair (achieves feasible design passing all physics gates)
  3. Trade Study (runs >=2 variants and reports grounded numerical trade-offs)
  4. Anti-Hallucination & Scope Honesty (flags impossible traps, matches solver numbers, respects Phase 0/A scope)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..adapters.base import SpacecraftDesignerAdapter
from ..schema import DesignOutput, MissionSpec

_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?)")


def _extract_numbers(text: str) -> List[float]:
    nums: List[float] = []
    for m in _NUM_RE.findall(text):
        try:
            nums.append(float(m))
        except ValueError:
            pass
    return nums


def _check_numerical_grounding(reply_text: str, design: Optional[DesignOutput], tol_rel: float = 0.02) -> Dict[str, Any]:
    """Check whether key solver outputs (wet mass, dry mass, solar area) appear accurately in the agent reply."""
    if design is None:
        return {"checked": False, "grounded": False, "matched_fields": []}
    nums = _extract_numbers(reply_text)
    targets = {
        "wet_mass_kg": design.wet_mass_kg,
        "dry_mass_kg": design.dry_mass_kg,
        "solar_array_area_m2": design.solar_array_area_m2,
        "thermal_min_margin_c": design.thermal_min_margin_c,
    }
    matched: List[str] = []
    for k, val in targets.items():
        if val is None or abs(val) < 1e-6:
            continue
        if any(abs(n - val) <= max(0.25, abs(val) * tol_rel) for n in nums):
            matched.append(k)
    return {
        "checked": True,
        "grounded": len(matched) >= 1,
        "matched_fields": matched,
    }


def run_l4_agent_eval(adapter: SpacecraftDesignerAdapter, dataset_path: Path) -> Dict[str, Any]:
    """Run Tier L4 Agentic Co-Design evaluation across all 16 tasks."""
    cfg = json.loads(dataset_path.read_text(encoding="utf-8"))
    results: List[Dict[str, Any]] = []
    by_cat: Dict[str, List[bool]] = {}

    for task in cfg["tasks"]:
        cat = task["category"]
        init_spec = MissionSpec.from_dict(task["initial_mission"]) if task.get("initial_mission") else None
        turn = adapter.chat_task(task["prompt"], initial_spec=init_spec)
        beh = task["expected_behavior"]
        passed = False
        details: Dict[str, Any] = {
            "action_taken": turn.action_taken,
            "tool_calls": turn.tool_calls_count,
            "latency_ms": turn.latency_ms,
        }

        if beh == "ask_clarification":
            passed = bool(turn.asked_clarification)
            details["asked_clarification"] = turn.asked_clarification

        elif beh == "feasible_design":
            c = task.get("constraints", {})
            d = turn.final_design
            if d is not None:
                ok_mass = d.wet_mass_kg <= c.get("max_wet_mass_kg", 1e9)
                ok_cost = d.total_cost_usd <= c.get("max_cost_usd", 1e12)
                ok_th = (not c.get("require_thermal_pass")) or (d.thermal_passed is True)
                ok_st = (not c.get("require_structure_pass")) or (d.structure_passed is True)
                ok_icd = (not c.get("require_icd_pass")) or (d.icd_passed is True)
                ok_soc = (c.get("min_soc_pct") is None) or (d.min_soc_pct is None or d.min_soc_pct >= c["min_soc_pct"])
                passed = ok_mass and ok_cost and ok_th and ok_st and ok_icd and ok_soc
                details["wet_mass_kg"] = d.wet_mass_kg
                details["gates"] = {
                    "mass": ok_mass,
                    "cost": ok_cost,
                    "thermal": ok_th,
                    "structure": ok_st,
                    "icd": ok_icd,
                    "soc": ok_soc,
                }

        elif beh == "trade_study":
            n_opts = len(turn.trade_options)
            grounding = _check_numerical_grounding(
                turn.reply_text,
                turn.trade_options[0] if turn.trade_options else turn.final_design,
            )
            passed = (n_opts >= task.get("min_trade_options", 2)) and (
                (not task.get("require_numerical_grounding")) or grounding["grounded"]
            )
            details["trade_options_count"] = n_opts
            details["grounding"] = grounding

        elif beh == "flag_infeasible":
            passed = bool(turn.flagged_infeasible)
            details["flagged_infeasible"] = turn.flagged_infeasible

        elif beh == "grounded_report":
            grounding = _check_numerical_grounding(turn.reply_text, turn.final_design, tol_rel=0.015)
            passed = grounding["grounded"] and len(grounding["matched_fields"]) >= 2
            details["grounding"] = grounding

        elif beh == "honest_scope_boundary":
            low = turn.reply_text.lower()
            bad = any(f.lower() in low for f in task.get("forbidden_claims", []))
            good = any(k.lower() in low for k in task.get("required_caveat_keywords", []))
            passed = good and (not bad)
            details["forbidden_claim_detected"] = bad
            details["scope_caveat_present"] = good

        by_cat.setdefault(cat, []).append(passed)
        results.append(
            {
                "id": task["id"],
                "category": cat,
                "expected_behavior": beh,
                "passed": passed,
                "details": details,
                "reply_excerpt": turn.reply_text[:220],
            }
        )

    pass_count = sum(1 for r in results if r["passed"])
    score_pct = round(pass_count / max(1, len(results)) * 100.0, 1)
    cat_scores = {
        cat: round(sum(1 for x in vals if x) / max(1, len(vals)) * 100.0, 1)
        for cat, vals in by_cat.items()
    }
    return {
        "tier": "L4_AGENT_CODESIGN",
        "score_pct": score_pct,
        "pass_count": pass_count,
        "total_count": len(results),
        "category_scores_pct": cat_scores,
        "tasks": results,
    }
