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


class LLM:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = OpenAI(
            base_url=self.settings.llm_base_url,
            api_key=self.settings.llm_api_key,
            timeout=self.settings.llm_timeout_s,
        )

    def structured[T: BaseModel](
        self, system: str, user: str, schema: type[T], thinking: bool = False
    ) -> StructuredResult[T]:
        """Ask for output matching `schema`; vLLM's guided decoding guarantees valid JSON."""
        start = time.perf_counter()
        response = self.client.chat.completions.create(
            model=self.settings.llm_served_name,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=self.settings.llm_temperature,
            seed=self.settings.llm_seed,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
            extra_body={"chat_template_kwargs": {"enable_thinking": thinking}},
        )
        latency = time.perf_counter() - start
        value = schema.model_validate_json(response.choices[0].message.content or "")
        usage = response.usage
        return StructuredResult(
            value=value,
            latency_s=latency,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )
