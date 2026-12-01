"""Klient Claude API. Claude jest tu trenerem, nie silnikiem: dostaje wyłącznie fakty ze Stockfisha
i python-chess, a każdy ruch, który wymieni, jest sprawdzany (patrz grounding.validate_moves)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)


class CoachUnavailable(Exception):
    """Brak klucza ANTHROPIC_API_KEY albo błąd połączenia z API."""


class CoachRefused(Exception):
    pass


@dataclass
class LLMResult:
    data: dict
    model: str


class CoachLLM(Protocol):
    model: str

    def generate(self, system: str, prompt: str, schema: dict) -> LLMResult: ...


class AnthropicCoach:
    def __init__(self, settings: Settings):
        import anthropic

        assert settings.anthropic_api_key is not None
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            timeout=settings.coach_timeout_s,
            max_retries=2,
        )
        self.model = settings.coach_model
        self.effort = settings.coach_effort

    def generate(self, system: str, prompt: str, schema: dict) -> LLMResult:
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=12000,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
            )
        except self._anthropic.AuthenticationError as exc:
            raise CoachUnavailable("Klucz ANTHROPIC_API_KEY jest nieprawidłowy") from exc
        except self._anthropic.APIError as exc:
            log.warning("Claude API error: %s", exc)
            raise CoachUnavailable(f"Claude API: {exc.__class__.__name__}") from exc
        if response.stop_reason == "refusal":
            raise CoachRefused("Claude odmówił odpowiedzi")
        if response.stop_reason == "max_tokens":
            raise CoachUnavailable("Odpowiedź trenera została ucięta (max_tokens)")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise CoachUnavailable("Pusta odpowiedź Claude")
        return LLMResult(data=json.loads(text), model=response.model)


_client: CoachLLM | None = None


def get_llm() -> CoachLLM | None:
    """Zależność FastAPI. None = trener AI niedostępny (brak klucza)."""
    global _client
    settings = get_settings()
    if settings.anthropic_api_key is None or not settings.anthropic_api_key.get_secret_value():
        return None
    if _client is None:
        _client = AnthropicCoach(settings)
    return _client
