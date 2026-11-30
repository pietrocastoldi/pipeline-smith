import dataclasses
from typing import Optional, Union


@dataclasses.dataclass
class LLMResponse:
    """Result of a single LLM call."""
    input_value: Union[str, dict]
    answer: Optional[str]
    elapsed_seconds: float
    input_tokens: int = 0
    output_tokens: int = 0
    error: Optional[str] = None


def estimate_tokens(text: str) -> int:
    """Estimate token count from text using the ~4 chars/token heuristic."""
    return max(1, len(text) // 4)
