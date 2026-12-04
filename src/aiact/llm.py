"""Client for the local LLM served by vLLM through its OpenAI-compatible API."""

import time
from dataclasses import dataclass

from openai import OpenAI
from pydantic import BaseModel

from aiact.config import Settings, get_settings


@dataclass
class StructuredResult[T: BaseModel]:
    value: T
    latency_s: float
    prompt_tokens: int
    completion_tokens: int


@dataclass
class TextResult:
    text: str
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    truncated: bool


class LLMOutputTruncated(RuntimeError):
    """The model hit the token limit before finishing its structured output."""


class LLM:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = OpenAI(
            base_url=self.settings.llm_base_url,
            api_key=self.settings.llm_api_key,
            timeout=self.settings.llm_timeout_s,
        )

    def structured[T: BaseModel](
        self,
        system: str,
        user: str,
        schema: type[T],
        thinking: bool = False,
        max_tokens: int = 1024,
    ) -> StructuredResult[T]:
        """Ask for output matching `schema`; vLLM's guided decoding guarantees valid JSON.

        Guided decoding constrains the format but not the length: without a token limit a
        model can loop inside a JSON string until the context is full (seen in M1).
        """
        start = time.perf_counter()
        response = self.client.chat.completions.create(
            model=self.settings.llm_served_name,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=self.settings.llm_temperature,
            seed=self.settings.llm_seed,
            max_tokens=max_tokens,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
            extra_body={"chat_template_kwargs": {"enable_thinking": thinking}},
        )
        latency = time.perf_counter() - start
        if response.choices[0].finish_reason == "length":
            raise LLMOutputTruncated(f"{schema.__name__} output exceeded {max_tokens} tokens")
        value = schema.model_validate_json(response.choices[0].message.content or "")
        usage = response.usage
        return StructuredResult(
            value=value,
            latency_s=latency,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

    def complete(self, system: str, user: str, max_tokens: int = 1200) -> TextResult:
        """Free-text answer. A cut-off answer is returned and marked, not raised."""
        start = time.perf_counter()
        response = self.client.chat.completions.create(
            model=self.settings.llm_served_name,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=self.settings.llm_temperature,
            seed=self.settings.llm_seed,
            max_tokens=max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        usage = response.usage
        return TextResult(
            text=(response.choices[0].message.content or "").strip(),
            latency_s=time.perf_counter() - start,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            truncated=response.choices[0].finish_reason == "length",
        )
