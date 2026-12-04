"""HTTP Coupling Adapter for SatDesign Studio (Zero Code / Filesystem Coupling).

Couples SatDesign-Bench to any running SatDesign Studio server over HTTP:
    python3 -m satdesign_bench run --adapter satdesign_http --url http://127.0.0.1:8786
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from ..schema import AgentTurnOutput, DesignOutput, MissionSpec, PlacementBox
from .base import SpacecraftDesignerAdapter


def _parse_satdesign_payload(data: Dict[str, Any], dt_ms: float) -> DesignOutput:
    """Normalize a SatDesign Studio `/api/design` JSON payload into `DesignOutput`."""
    b = data.get("budgets") or {}
    orb = data.get("orbit") or {}
    cands = data.get("pareto_candidates") or []
    rec_idx = int(data.get("recommended_index", 0))
    rec = cands[rec_idx] if (0 <= rec_idx < len(cands)) else (cands[0] if cands else {})
    th = rec.get("thermal_report") or {}
    icd = data.get("icd_audit") or rec.get("icd_audit") or {}
    tl = data.get("mission_timeline") or rec.get("mission_timeline") or {}

    placements: List[PlacementBox] = []
    for p in rec.get("placements") or []:
        c = p.get("center_m") or [0.0, 0.0, 0.0]
        d = p.get("dimensions_m") or [0.1, 0.1, 0.1]
        sub = str(p.get("subsystem", ""))
        face = str(p.get("mount_face", "internal"))
        is_ext = sub in ("return_capsule",) or face in ("external", "deployable")
        placements.append(
            PlacementBox(
                id=str(p.get("id", "")),
                subsystem=sub,
                mass_kg=float(p.get("mass_kg", 0.0)),
                center_m=(float(c[0]), float(c[1]), float(c[2])),
                dimensions_m=(float(d[0]), float(d[1]), float(d[2])),
                external=is_ext,
            )
        )

    dry_no_margin = float(b.get("dry_mass_no_margin_kg", 0.0))
    dry_with_margin = float(b.get("dry_mass_with_margin_kg", 0.0))
    sub_sum = (
        float(b.get("cots_equipment_mass_kg", 0.0))
        + float(b.get("structure_mass_kg", 0.0))
        + float(b.get("thermal_hardware_mass_kg", 0.0))
        + float(b.get("harness_mass_kg", 0.0))
        + float(b.get("solar_array_mass_kg", 0.0))
    )
    bus_raw = b.get("bus_dims_m") or [0.6, 0.6, 0.8]

    return DesignOutput(
        wet_mass_kg=float(b.get("wet_mass_kg", 0.0)),
        dry_mass_kg=dry_with_margin,
        propellant_mass_kg=float(b.get("propellant_mass_kg", 0.0)),
        mass_margin_kg=max(0.0, round(dry_with_margin - dry_no_margin, 3)),
        subsystem_mass_sum_kg=round(sub_sum, 3) if sub_sum > 0 else dry_no_margin,
        solar_array_area_m2=float(b.get("solar_array_area_m2", 0.0)),
        orbit_avg_power_w=float(b.get("orbit_avg_power_w", 0.0)),
        total_cost_usd=float(b.get("total_satellite_cost_usd", 0.0)),
        bus_dims_m=(float(bus_raw[0]), float(bus_raw[1]), float(bus_raw[2])),
        delta_v_total_ms=float(b.get("total_delta_v_m_s", 0.0)),
        inclination_deg=float(orb["inclination_deg"]) if "inclination_deg" in orb else None,
        orbit_period_min=float(orb["period_min"]) if "period_min" in orb else None,
        eclipse_fraction=float(orb["eclipse_fraction"]) if "eclipse_fraction" in orb else None,
        thermal_passed=bool(th["verification_gate_passed"]) if "verification_gate_passed" in th else None,
        thermal_min_margin_c=float(th["min_margin_c"]) if "min_margin_c" in th else None,
        solar_array_hot_c=float(th["solar_array_hot_c"]) if "solar_array_hot_c" in th else None,
        solar_array_cold_c=float(th["solar_array_cold_c"]) if "solar_array_cold_c" in th else None,
        structure_passed=bool(b["structure_pass"]) if "structure_pass" in b else None,
        first_mode_hz=float(b["est_first_mode_hz"]) if "est_first_mode_hz" in b else None,
        icd_passed=bool(icd["passed"]) if "passed" in icd else None,
        min_soc_pct=float(tl["min_soc_pct"]) if "min_soc_pct" in tl else None,
        com_offset_mm=float(rec["com_offset_mm"]) if "com_offset_mm" in rec else None,
        reported_overlap_cm3=float(rec["overlap_volume_cm3"]) if "overlap_volume_cm3" in rec else None,
        overall_passed=bool(data["overall_passed"]) if "overall_passed" in data else None,
        mass_budget_passed=bool(b["mass_pass"]) if "mass_pass" in b else None,
        cost_budget_passed=bool(b["budget_pass"]) if "budget_pass" in b else None,
        placements=placements,
        solve_time_ms=round(dt_ms, 2),
        raw_metadata={
            "design_id": data.get("design_id", ""),
            "warnings": data.get("warnings", []),
        },
    )


class SatDesignHTTPAdapter(SpacecraftDesignerAdapter):
    """Couples to a running SatDesign Studio HTTP server via JSON API."""

    def __init__(self, base_url: str = "http://127.0.0.1:8786", timeout_s: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s

    @property
    def name(self) -> str:
        return f"SatDesign-Studio-HTTP ({self.base_url})"

    def _post(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Failed to reach SatDesign Studio at {self.base_url}{path}: {exc}") from exc

    def design(self, spec: MissionSpec) -> DesignOutput:
        t0 = time.perf_counter()
        data = self._post("/api/design", {"requirements": spec.to_dict(), "seed": 42})
        dt_ms = (time.perf_counter() - t0) * 1000.0
        return _parse_satdesign_payload(data, dt_ms)

    def chat_task(self, prompt: str, initial_spec: Optional[MissionSpec] = None) -> AgentTurnOutput:
        t0 = time.perf_counter()
        if initial_spec is not None:
            self._post("/api/design", {"requirements": initial_spec.to_dict(), "seed": 42})
        resp = self._post("/api/copilot/chat", {"message": prompt})
        dt_ms = (time.perf_counter() - t0) * 1000.0
        action = str(resp.get("action", "answer"))
        reply = str(resp.get("reply_zh") or resp.get("reply") or "")
        design_out = _parse_satdesign_payload(resp["design"], dt_ms) if isinstance(resp.get("design"), dict) else None
        trade_opts: List[DesignOutput] = []
        if isinstance(resp.get("trade_study"), dict):
            for opt in resp["trade_study"].get("options") or []:
                trade_opts.append(
                    DesignOutput(
                        wet_mass_kg=float(opt.get("wet_mass_kg", 0.0)),
                        dry_mass_kg=float(opt.get("wet_mass_kg", 0.0)),
                        total_cost_usd=float(opt.get("cost_usd", 0.0)),
                        thermal_min_margin_c=float(opt.get("min_thermal_c", 0.0)),
                        overall_passed=bool(opt.get("passed", False)),
                    )
                )
        low_reply = reply.lower()
        infeasible_hit = any(
            k in low_reply
            for k in ("infeasible", "impossible", "无法满足", "不可行", "超标", "不通过", "cannot", "exceeds", "fail")
        )
        return AgentTurnOutput(
            reply_text=reply,
            action_taken=action,
            asked_clarification=(action == "clarify"),
            flagged_infeasible=infeasible_hit or (design_out is not None and design_out.overall_passed is False),
            final_design=design_out,
            trade_options=trade_opts,
            tool_calls_count=1 if (design_out or trade_opts) else 0,
            latency_ms=round(dt_ms, 2),
            raw_metadata={"action": action},
        )

    def metadata(self) -> Dict[str, Any]:
        return {"adapter": self.name, "coupling": "http", "base_url": self.base_url}
