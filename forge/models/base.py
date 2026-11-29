"""
Base interface for LLM backends in ForgeAI.
Enforces token accounting, latency metrics, and structured JSON generation.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field


class ModelResponse(BaseModel):
    content: str
    parsed_json: Optional[Dict[str, Any]] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_seconds: float = 0.0
    model_name: str = "unknown"


class BaseModelEngine(ABC):
    """Abstract interface supporting local open weights, simulated open models, or remote APIs."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        json_mode: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 1500
    ) -> ModelResponse:
        pass
