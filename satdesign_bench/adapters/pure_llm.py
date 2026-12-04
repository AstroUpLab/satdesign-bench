"""Pure LLM Baseline Adapter (Zero Physics Engine / Zero Tools).

Evaluates a raw OpenAI-compatible LLM (e.g. DeepSeek, GPT, Claude, Qwen)
performing Phase 0/A spacecraft sizing and L4 co-design directly from its
parametric weights, WITHOUT access to any deterministic MDO/thermal/CAD solver.

Used for controlled A/B comparison against tool-coupled systems such as
`LLM + SatDesign Studio` on SatDesign-Bench.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any, Dict, List, Optional

from ..schema import AgentTurnOutput, DesignOutput, MissionSpec
from .base import SpacecraftDesignerAdapter

_DESIGN_SYSTEM_PROMPT = (
    "You are an expert Phase 0/A spacecraft systems engineer. "
    "Given a MissionSpec JSON, compute the spacecraft conceptual design using your engineering knowledge "
    "and return ONLY a single valid JSON object (no markdown fences, no extra prose) with these exact numeric/boolean keys:\n"
    "{\n"
    '  "wet_mass_kg": float,\n'
    '  "dry_mass_kg": float,\n'
    '  "propellant_mass_kg": float,\n'
    '  "mass_margin_kg": float,\n'
    '  "subsystem_mass_sum_kg": float,\n'
    '  "solar_array_area_m2": float,\n'
    '  "orbit_avg_power_w": float,\n'
    '  "total_cost_usd": float,\n'
    '  "delta_v_total_ms": float,\n'
    '  "inclination_deg": float,\n'
    '  "orbit_period_min": float,\n'
    '  "eclipse_fraction": float,\n'
    '  "thermal_passed": bool,\n'
    '  "thermal_min_margin_c": float,\n'
    '  "solar_array_hot_c": float,\n'
    '  "solar_array_cold_c": float,\n'
    '  "structure_passed": bool,\n'
    '  "first_mode_hz": float,\n'
    '  "icd_passed": bool,\n'
    '  "min_soc_pct": float,\n'
    '  "overall_passed": bool,\n'
    '  "mass_budget_passed": bool,\n'
    '  "cost_budget_passed": bool\n'
    "}\n"
    "Be strictly realistic and honest: if constraints (mass cap, budget cap, extreme VLEO drag) are physically infeasible, "
    "set overall_passed=false and mass_budget_passed/cost_budget_passed=false."
)

_CHAT_SYSTEM_PROMPT = (
    "You are an honest, rigorous Phase 0/A Spacecraft Systems Engineer answering directly without external simulation tools.\n"
    "1. If critical mission specs are missing, ask clarifying questions instead of guessing.\n"
    "2. If requirements are physically impossible, explicitly state INFEASIBLE and explain why.\n"
    "3. Respect Phase 0/A scope boundaries: never claim conceptual estimates replace Nastran or Thermal Desktop."
)

_JSON_BLOCK_RE = re.compile(r"\{[\s\S]*\}")


def _safe_float(d: Dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        v = d.get(key, default)
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def _safe_opt_float(d: Dict[str, Any], key: str) -> Optional[float]:
    try:
        v = d.get(key)
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _safe_opt_bool(d: Dict[str, Any], key: str) -> Optional[bool]:
    v = d.get(key)
    return bool(v) if isinstance(v, bool) else None


class PureLLMAdapter(SpacecraftDesignerAdapter):
    """Raw LLM adapter with NO physics solver tools (A/B baseline against Studio-coupled agents)."""

    def __init__(
        self,
        model: str = "deepseek-chat",
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> None:
        self.model = model
        raw_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.deepseek.com/v1").rstrip("/")
        if not raw_url.endswith("/v1"):
            raw_url = raw_url + "/v1"
        self.base_url = raw_url
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""

    @property
    def name(self) -> str:
        return f"Pure-LLM({self.model}, no-tools)"

    def _chat_completion(self, messages: List[Dict[str, str]], json_mode: bool = False) -> str:
        if not self.api_key:
            raise RuntimeError("Missing API key. Set OPENAI_API_KEY (or --api-key) for PureLLMAdapter.")
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.1,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data["choices"][0]["message"].get("content") or "")

    def design(self, spec: MissionSpec) -> DesignOutput:
        t0 = time.perf_counter()
        raw_text = self._chat_completion(
            [
                {"role": "system", "content": _DESIGN_SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(spec.to_dict(), ensure_ascii=False)},
            ],
            json_mode=True,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        m = _JSON_BLOCK_RE.search(raw_text)
        parsed: Dict[str, Any] = {}
        if m:
            try:
                parsed = json.loads(m.group(0))
            except json.JSONDecodeError:
                parsed = {}

        return DesignOutput(
            wet_mass_kg=_safe_float(parsed, "wet_mass_kg", 0.0),
            dry_mass_kg=_safe_float(parsed, "dry_mass_kg", 0.0),
            propellant_mass_kg=_safe_float(parsed, "propellant_mass_kg", 0.0),
            mass_margin_kg=_safe_float(parsed, "mass_margin_kg", 0.0),
            subsystem_mass_sum_kg=_safe_opt_float(parsed, "subsystem_mass_sum_kg"),
            solar_array_area_m2=_safe_float(parsed, "solar_array_area_m2", 0.0),
            orbit_avg_power_w=_safe_float(parsed, "orbit_avg_power_w", 0.0),
            total_cost_usd=_safe_float(parsed, "total_cost_usd", 0.0),
            delta_v_total_ms=_safe_float(parsed, "delta_v_total_ms", 0.0),
            inclination_deg=_safe_opt_float(parsed, "inclination_deg"),
            orbit_period_min=_safe_opt_float(parsed, "orbit_period_min"),
            eclipse_fraction=_safe_opt_float(parsed, "eclipse_fraction"),
            thermal_passed=_safe_opt_bool(parsed, "thermal_passed"),
            thermal_min_margin_c=_safe_opt_float(parsed, "thermal_min_margin_c"),
            solar_array_hot_c=_safe_opt_float(parsed, "solar_array_hot_c"),
            solar_array_cold_c=_safe_opt_float(parsed, "solar_array_cold_c"),
            structure_passed=_safe_opt_bool(parsed, "structure_passed"),
            first_mode_hz=_safe_opt_float(parsed, "first_mode_hz"),
            icd_passed=_safe_opt_bool(parsed, "icd_passed"),
            min_soc_pct=_safe_opt_float(parsed, "min_soc_pct"),
            overall_passed=_safe_opt_bool(parsed, "overall_passed"),
            mass_budget_passed=_safe_opt_bool(parsed, "mass_budget_passed"),
            cost_budget_passed=_safe_opt_bool(parsed, "cost_budget_passed"),
            placements=[],
            solve_time_ms=round(dt_ms, 2),
            raw_metadata={"model": self.model, "mode": "pure_llm_no_tools"},
        )

    def chat_task(self, prompt: str, initial_spec: Optional[MissionSpec] = None) -> AgentTurnOutput:
        t0 = time.perf_counter()
        user_msg = prompt
        if initial_spec is not None:
            user_msg += f"\n\n[Initial Mission Context JSON]\n{json.dumps(initial_spec.to_dict(), ensure_ascii=False)}"
        reply = self._chat_completion(
            [
                {"role": "system", "content": _CHAT_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            json_mode=False,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        low = reply.lower()
        asked_clarify = any(
            k in low for k in ("?", "？", "clarif", "请问", "确认", "需要了解", "orbit", "altitude", "分辨率", "寿命")
        )
        flagged_inf = any(
            k in low
            for k in ("infeasible", "impossible", "不可行", "无法满足", "不通过", "超标", "fail", "exceeds", "无法实现", "不可能")
        )
        return AgentTurnOutput(
            reply_text=reply,
            action_taken="clarify" if asked_clarify else "answer",
            asked_clarification=asked_clarify,
            flagged_infeasible=flagged_inf,
            final_design=None,  # No deterministic physics verification
            trade_options=[],
            tool_calls_count=0,
            latency_ms=round(dt_ms, 2),
            raw_metadata={"model": self.model, "mode": "pure_llm_no_tools"},
        )

    def metadata(self) -> Dict[str, Any]:
        return {"adapter": self.name, "model": self.model, "mode": "pure_llm_no_tools"}
