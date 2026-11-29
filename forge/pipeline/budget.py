"""
Budget Enforcement Module (Stretch Goal).
Tracks token and latency consumption with early stopping when an optimization
iteration stops paying for itself.
"""

from __future__ import annotations
import time
from typing import Dict, Any, Tuple
from pydantic import BaseModel, Field


class BudgetConfig(BaseModel):
    max_tokens: int = 150000
    max_latency_seconds: float = 180.0
    min_improvement_delta: float = 0.02  # Stop if score gain is under 2%


class BudgetTracker:
    """Manages resource limits and evaluates ROI per optimization iteration."""

    def __init__(self, config: BudgetConfig = BudgetConfig()):
        self.config = config
        self.consumed_tokens = 0
        self.start_time = time.time()
        self.iteration_history = []

    def record_usage(self, tokens: int):
        self.consumed_tokens += tokens

    def elapsed_seconds(self) -> float:
        return round(time.time() - self.start_time, 2)

    def check_budget_exceeded(self) -> Tuple[bool, str]:
        if self.consumed_tokens >= self.config.max_tokens:
            return True, f"Token budget exhausted ({self.consumed_tokens} >= {self.config.max_tokens})"
        if self.elapsed_seconds() >= self.config.max_latency_seconds:
            return True, f"Latency budget exhausted ({self.elapsed_seconds()}s >= {self.config.max_latency_seconds}s)"
        return False, "Budget healthy"

    def should_stop_early(self, score_before: float, score_after: float) -> Tuple[bool, str]:
        delta = score_after - score_before
        self.iteration_history.append({"score_before": score_before, "score_after": score_after, "delta": delta})

        if delta < self.config.min_improvement_delta and len(self.iteration_history) > 1:
            return True, f"Early stopping triggered: Optimization yield ({delta:.3f}) below threshold ({self.config.min_improvement_delta:.3f})."
        return False, "Proceed"

    def summary(self) -> Dict[str, Any]:
        return {
            "tokens_consumed": self.consumed_tokens,
            "max_tokens": self.config.max_tokens,
            "elapsed_seconds": self.elapsed_seconds(),
            "max_latency_seconds": self.config.max_latency_seconds,
            "budget_status": "Healthy" if self.consumed_tokens < self.config.max_tokens else "Exceeded"
        }
