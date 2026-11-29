"""
Remote LLM engine supporting OpenAI, Groq, or compatible OpenAI-spec endpoints.
"""

from __future__ import annotations
import os
import time
import json
from typing import Dict, Any, List, Optional
from forge.models.base import BaseModelEngine, ModelResponse


class RemoteModelEngine(BaseModelEngine):
    """Client for hosted inference APIs (Groq, OpenAI, Ollama)."""

    def __init__(self, api_key: Optional[str] = None, model_name: str = "llama-3.1-8b-instant", base_url: Optional[str] = None):
        self.api_key = api_key or os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.model_name = model_name
        self.base_url = base_url

        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=self.api_key, base_url=self.base_url) if self.api_key else None
        except Exception:
            self.client = None

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        json_mode: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 1500
    ) -> ModelResponse:
        if not self.client:
            raise RuntimeError("Remote API client is not initialized or API key missing.")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        start = time.time()
        resp = self.client.chat.completions.create(**kwargs)
        latency = time.time() - start

        content = resp.choices[0].message.content or ""
        parsed = None
        if json_mode:
            try:
                parsed = json.loads(content)
            except Exception:
                pass

        p_tokens = resp.usage.prompt_tokens if resp.usage else len(prompt) // 4
        c_tokens = resp.usage.completion_tokens if resp.usage else len(content) // 4

        return ModelResponse(
            content=content,
            parsed_json=parsed,
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            total_tokens=p_tokens + c_tokens,
            latency_seconds=round(latency, 3),
            model_name=self.model_name
        )
