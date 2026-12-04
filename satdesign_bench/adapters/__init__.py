"""Adapter registry for coupling SatDesign-Bench to any spacecraft designer or LLM agent."""

from .base import SpacecraftDesignerAdapter
from .baseline_smad import BaselineSMADAdapter
from .openai_agent import OpenAIAgentAdapter
from .satdesign_http import SatDesignHTTPAdapter
from .satdesign_local import SatDesignLocalAdapter

__all__ = [
    "SpacecraftDesignerAdapter",
    "BaselineSMADAdapter",
    "SatDesignHTTPAdapter",
    "SatDesignLocalAdapter",
    "OpenAIAgentAdapter",
]
