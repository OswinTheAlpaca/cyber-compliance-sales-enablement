from typing import Mapping, Optional

from library.gemini_reranker import GeminiQuestionReranker
from library.reranker import QuestionReranker


def create_question_reranker(
    environment: Mapping[str, str],
) -> Optional[QuestionReranker]:
    # Keep provider selection outside the lookup logic so another adapter can be added.
    provider = environment.get("RERANKER_PROVIDER", "none").strip().lower()
    if provider == "none":
        return None
    if provider != "gemini":
        raise ValueError(f"Unsupported reranker provider: {provider}")

    api_key = environment.get("GEMINI_API_KEY", "").strip()
    model = environment.get("GEMINI_MODEL", "").strip()
    # Fail during startup instead of silently disabling a requested provider.
    if not api_key or not model:
        raise ValueError(
            "GEMINI_API_KEY and GEMINI_MODEL are required when using Gemini."
        )

    return GeminiQuestionReranker(api_key, model)
