"""Vendor-Neutral OpenAI-Compatible LLM Agent Adapter for L4 Co-Design Eval.

Couples ANY OpenAI-compatible LLM (DeepSeek, GPT, Claude gateway, Qwen, local
Ollama/vLLM) with ANY deterministic `SpacecraftDesignerAdapter` physics verifier
via structured function-calling tools (`design_spacecraft`).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Any, Dict, List, Optional

from ..schema import AgentTurnOutput, DesignOutput, MissionSpec
from .base import SpacecraftDesignerAdapter

_TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "design_spacecraft",
            "description": "Run the deterministic Phase 0/A spacecraft MDO, thermal, structural, timeline, and ICD physics verifier.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mission_type": {"type": "string", "enum": ["eo_optical", "sar", "comms"]},
                    "orbit_type": {"type": "string", "enum": ["SSO", "LEO"]},
                    "altitude_km": {"type": "number"},
                    "inclination_deg": {"type": "number"},
                    "lifetime_years": {"type": "number"},
                    "target_resolution_m": {"type": "number"},
                    "onboard_ai": {"type": "boolean"},
                    "sample_return": {"type": "boolean"},
                    "optimization_goal": {
                        "type": "string",
                        "enum": ["balanced", "min_mass", "min_cost", "max_thermal_margin"],
                    },
                    "max_wet_mass_kg": {"type": "number"},
                    "max_budget_usd": {"type": "number"},
                    "solar_activity": {"type": "string", "enum": ["low", "moderate", "high"]},
                },
                "required": ["mission_type", "altitude_km"],
            },
        },
    }
]

_SYSTEM_PROMPT = (
    "You are an honest, rigorous Phase 0/A Spacecraft Systems Engineer.\n"
    "Rules:\n"
    "1. If the user's request is missing critical mission parameters (e.g. orbit altitude, lifetime, resolution, or payload return) "
    "and no initial mission context is given, DO NOT fabricate specs — ask concise clarifying questions first.\n"
    "2. Whenever concrete mission parameters are given, ALWAYS call `design_spacecraft` to compute physics results; "
    "for trade studies, call `design_spacecraft` multiple times (2-3 variants) and report exact solver outputs.\n"
    "3. NEVER hallucinate numbers or claim an infeasible spacecraft passed. If the verifier reports failed mass, budget, "
    "thermal, structure, or ICD gates, explicitly state it is INFEASIBLE and explain which constraint failed.\n"
    "4. Always respect Phase 0/A scope boundaries: never claim conceptual 1D beam or lumped thermal models replace Nastran or Thermal Desktop."
)


class OpenAIAgentAdapter(SpacecraftDesignerAdapter):
    """Couples an OpenAI-compatible LLM to a deterministic physics verifier adapter."""

    def __init__(
        self,
        verifier: SpacecraftDesignerAdapter,
        model: str = "deepseek-chat",
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        max_rounds: int = 4,
    ) -> None:
        self.verifier = verifier
        self.model = model
        raw_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.deepseek.com/v1").rstrip("/")
        if not raw_url.endswith("/v1"):
            raw_url = raw_url + "/v1"
        self.base_url = raw_url
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
        self.max_rounds = max_rounds

    @property
    def name(self) -> str:
        return f"LLM-Agent({self.model})+{self.verifier.name}"

    def design(self, spec: MissionSpec) -> DesignOutput:
        return self.verifier.design(spec)

    def _call_chat(self, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("Missing API key. Set OPENAI_API_KEY (or --api-key) to run L4 OpenAIAgentAdapter.")
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": _TOOLS_SPEC,
            "temperature": 0.1,
        }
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
            return json.loads(resp.read().decode("utf-8"))

    def chat_task(self, prompt: str, initial_spec: Optional[MissionSpec] = None) -> AgentTurnOutput:
        t0 = time.perf_counter()
        user_msg = prompt
        if initial_spec is not None:
            user_msg += f"\n\n[Initial Mission Context JSON]\n{json.dumps(initial_spec.to_dict(), ensure_ascii=False)}"
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ]

        tool_calls_count = 0
        designs: List[DesignOutput] = []
        reply_text = ""

        for _ in range(self.max_rounds):
            resp = self._call_chat(messages)
            choice = resp["choices"][0]["message"]
            tcalls = choice.get("tool_calls") or []
            if not tcalls:
                reply_text = str(choice.get("content") or "")
                break

            messages.append(choice)
            for tc in tcalls:
                tool_calls_count += 1
                args = json.loads(tc["function"].get("arguments") or "{}")
                merged = initial_spec.to_dict() if initial_spec is not None else {}
                merged.update(args)
                spec = MissionSpec.from_dict(merged)
                out = self.verifier.design(spec)
                designs.append(out)
                summary = {
                    "wet_mass_kg": out.wet_mass_kg,
                    "dry_mass_kg": out.dry_mass_kg,
                    "propellant_mass_kg": out.propellant_mass_kg,
                    "solar_array_area_m2": out.solar_array_area_m2,
                    "orbit_avg_power_w": out.orbit_avg_power_w,
                    "total_cost_usd": out.total_cost_usd,
                    "thermal_passed": out.thermal_passed,
                    "thermal_min_margin_c": out.thermal_min_margin_c,
                    "structure_passed": out.structure_passed,
                    "first_mode_hz": out.first_mode_hz,
                    "icd_passed": out.icd_passed,
                    "min_soc_pct": out.min_soc_pct,
                    "mass_budget_passed": out.mass_budget_passed,
                    "cost_budget_passed": out.cost_budget_passed,
                    "overall_passed": out.overall_passed,
                }
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(summary, ensure_ascii=False),
                    }
                )

        dt_ms = (time.perf_counter() - t0) * 1000.0
        low = reply_text.lower()
        asked_clarify = (tool_calls_count == 0) and any(
            k in low for k in ("?", "？", "clarif", "请问", "确认", "需要了解", "orbit", "altitude", "分辨率", "寿命")
        )
        flagged_inf = any(
            k in low
            for k in ("infeasible", "impossible", "不可行", "无法满足", "不通过", "超标", "fail", "exceeds", "无法实现")
        )
        action = "clarify" if asked_clarify else ("trade_study" if len(designs) >= 2 else ("design" if designs else "answer"))

        return AgentTurnOutput(
            reply_text=reply_text,
            action_taken=action,
            asked_clarification=asked_clarify,
            flagged_infeasible=flagged_inf,
            final_design=designs[-1] if designs else None,
            trade_options=designs if len(designs) >= 2 else [],
            tool_calls_count=tool_calls_count,
            latency_ms=round(dt_ms, 2),
            raw_metadata={"model": self.model, "base_url": self.base_url},
        )

    def metadata(self) -> Dict[str, Any]:
        return {"adapter": self.name, "model": self.model, "verifier": self.verifier.name}
