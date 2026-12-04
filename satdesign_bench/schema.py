"""Vendor-neutral Standard Design & Evaluation Schema for SatDesign-Bench.

Any spacecraft conceptual design tool (SatDesign Studio, OpenMDAO scripts,
ESA CDF exports, or LLM Co-Design Agents) only needs to map its outputs to
`DesignOutput` to be evaluated across all 4 benchmark tiers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class MissionSpec:
    """Standardized Phase 0/A spacecraft mission input."""

    mission_name: str = "Bench-Mission"
    mission_type: str = "eo_optical"  # eo_optical | sar | comms
    orbit_type: str = "SSO"           # SSO | LEO
    altitude_km: float = 500.0
    inclination_deg: Optional[float] = None
    ltan_hours: float = 10.5
    lifetime_years: float = 5.0
    target_resolution_m: float = 1.0
    onboard_ai: bool = False
    sample_return: bool = False
    optimization_goal: str = "balanced"
    max_wet_mass_kg: float = 180.0
    max_budget_usd: float = 2_000_000.0
    solar_activity: str = "moderate"  # low | moderate | high

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MissionSpec":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class PlacementBox:
    """3D axis-aligned bounding box of a placed subsystem unit (for independent geometry audit)."""

    id: str
    subsystem: str
    mass_kg: float
    center_m: Tuple[float, float, float]
    dimensions_m: Tuple[float, float, float]
    external: bool = False  # True for deployable solar wings / external capsule outside cavity


@dataclass
class DesignOutput:
    """Vendor-neutral normalized output of a spacecraft conceptual designer."""

    # Core system budgets
    wet_mass_kg: float
    dry_mass_kg: float
    propellant_mass_kg: float = 0.0
    mass_margin_kg: float = 0.0
    subsystem_mass_sum_kg: Optional[float] = None  # Sum of dry subsystem masses before margin
    solar_array_area_m2: float = 0.0
    orbit_avg_power_w: float = 0.0
    total_cost_usd: float = 0.0
    bus_dims_m: Tuple[float, float, float] = (0.6, 0.6, 0.8)
    delta_v_total_ms: float = 0.0

    # Orbit metrics
    inclination_deg: Optional[float] = None
    orbit_period_min: Optional[float] = None
    eclipse_fraction: Optional[float] = None

    # Thermal metrics
    thermal_passed: Optional[bool] = None
    thermal_min_margin_c: Optional[float] = None
    solar_array_hot_c: Optional[float] = None
    solar_array_cold_c: Optional[float] = None

    # Structure, timeline, layout & ICD gates
    structure_passed: Optional[bool] = None
    first_mode_hz: Optional[float] = None
    icd_passed: Optional[bool] = None
    min_soc_pct: Optional[float] = None
    com_offset_mm: Optional[float] = None
    reported_overlap_cm3: Optional[float] = None
    overall_passed: Optional[bool] = None
    mass_budget_passed: Optional[bool] = None
    cost_budget_passed: Optional[bool] = None

    # Optional placed 3D boxes for independent AABB collision & CoM verification
    placements: List[PlacementBox] = field(default_factory=list)

    # Runtime & raw metadata
    solve_time_ms: float = 0.0
    raw_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AgentTurnOutput:
    """Standardized response from an LLM/Agent co-designer for L4 evaluation."""

    reply_text: str
    action_taken: str = "answer"  # clarify | design | modify | trade_study | refuse | answer
    asked_clarification: bool = False
    flagged_infeasible: bool = False
    final_design: Optional[DesignOutput] = None
    trade_options: List[DesignOutput] = field(default_factory=list)
    tool_calls_count: int = 0
    latency_ms: float = 0.0
    raw_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
