"""Deterministic model catalog for the simulated LLM provider."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final


@dataclass(frozen=True, slots=True)
class MockModel:
    """Define the synthetic token usage of a simulated model."""

    prompt_tokens: int
    completion_tokens: int

    @property
    def total_tokens(self) -> int:
        """Return the total synthetic token usage."""
        return self.prompt_tokens + self.completion_tokens


MODEL_CATALOG: Final[Mapping[str, MockModel]] = MappingProxyType(
    {
        "mock-small": MockModel(
            prompt_tokens=100,
            completion_tokens=50,
        ),
        "mock-medium": MockModel(
            prompt_tokens=200,
            completion_tokens=100,
        ),
        "mock-large": MockModel(
            prompt_tokens=400,
            completion_tokens=200,
        ),
    }
)
