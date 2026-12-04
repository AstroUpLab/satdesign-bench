"""Abstract Adapter Interface for SatDesign-Bench."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from ..schema import AgentTurnOutput, DesignOutput, MissionSpec


class SpacecraftDesignerAdapter(ABC):
    """Minimal contract required to evaluate a spacecraft designer on L1–L4."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name displayed on benchmark scorecards & leaderboards."""

    @abstractmethod
    def design(self, spec: MissionSpec) -> DesignOutput:
        """Run conceptual design sizing for `spec` and return normalized `DesignOutput`."""

    def chat_task(self, prompt: str, initial_spec: Optional[MissionSpec] = None) -> AgentTurnOutput:
        """Optional L4 Agentic Co-Design entry point."""
        raise NotImplementedError(f"Adapter '{self.name}' does not implement L4 chat_task().")

    def metadata(self) -> Dict[str, Any]:
        return {"adapter": self.name}
