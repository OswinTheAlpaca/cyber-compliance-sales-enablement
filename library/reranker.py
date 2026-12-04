from typing import NamedTuple, Optional, Protocol


# Providers receive only candidate IDs and question text, and return an ID or defer.
class RerankCandidate(NamedTuple):
    candidate_id: str
    question: str


# Keep provider-specific APIs out of the lookup and release-policy code.
class QuestionReranker(Protocol):
    def select_candidate(
        self,
        query: str,
        candidates: list[RerankCandidate],
    ) -> Optional[str]:
        ...
