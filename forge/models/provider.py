"""
Model Provider Factory: Automatically selects the best available engine.
"""

from __future__ import annotations
import os
from typing import Optional
from forge.models.base import BaseModelEngine
from forge.models.local_open_engine import LocalOpenModelEngine
from forge.models.remote_engine import RemoteModelEngine


def get_model_engine(preferred_engine: Optional[str] = None, model_name: Optional[str] = None) -> BaseModelEngine:
    """
    Returns an instantiated model engine.
    If GROQ_API_KEY or OPENAI_API_KEY is present and preferred_engine is 'remote',
    uses RemoteModelEngine. Otherwise falls back to deterministic LocalOpenModelEngine.
    """
    has_remote_key = bool(os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY"))

    if preferred_engine == "remote" and has_remote_key:
        name = model_name or ("llama-3.1-8b-instant" if os.getenv("GROQ_API_KEY") else "gpt-4o-mini")
        base_url = "https://api.groq.com/openai/v1" if os.getenv("GROQ_API_KEY") else None
        return RemoteModelEngine(model_name=name, base_url=base_url)

    # Default to robust local open-model engine for guaranteed offline/unattended execution
    return LocalOpenModelEngine(model_name=model_name or "open-model-8b-local")
