# Conservatively match user questions to the local answer library.

import re
from typing import NamedTuple, Optional

from rapidfuzz import fuzz

from library.normalizer import normalize_text
from library.reranker import QuestionReranker, RerankCandidate

# Require a very close lexical match before considering an answer.
SIMILARITY_THRESHOLD = 95
# Lower floor only for candidate retrieval; the reranker must confirm the intent.
RERANKER_CANDIDATE_THRESHOLD = 70
# Bound model input to the top few candidates.
MAX_RERANK_CANDIDATES = 5
# A query needs two meaningful terms so generic fragments do not match alone.
MIN_QUERY_TERMS = 2
STOP_WORDS = {
    "a", "an", "and", "are", "at", "can", "do", "does", "for", "have",
    "how", "in", "is", "it", "of", "on", "the", "to", "we", "what",
    "when", "where", "which", "who", "why", "with", "you", "your",
}
# Fuzzy partial matching must not treat a negated question as equivalent.
NEGATION_TERMS = {"not", "no", "never", "without", "cannot", "cant", "wont"}
# Keep aliases explicit and reviewable rather than guessing at new synonyms.
TERM_ALIASES = {
    "mfa": "multi factor authentication",
    "multi factor auth": "multi factor authentication",
    "multifactor authentication": "multi factor authentication",
    "multifactor auth": "multi factor authentication",
}


# Match outcome: matched, no_match, or ambiguous.
class LookupResult(NamedTuple):
    status: str
    entry: Optional[dict] = None


# Normalize punctuation and expand only explicitly supported aliases.
def _normalize_for_matching(text: str) -> str:
    normalized = normalize_text(text)
    for alias, canonical_term in TERM_ALIASES.items():
        normalized = re.sub(
            rf"\b{re.escape(alias)}\b",
            canonical_term,
            normalized,
        )
    return normalized


# Return a unique high-confidence match, or fail closed.
# Token sorting tolerates word-order changes; partial matching supports shorter queries.
# If multiple entries clear the threshold, the caller must clarify.
def lookup_question(
    query: str,
    entries: list[dict],
    reranker: Optional[QuestionReranker] = None,
) -> LookupResult:
    normalized_query = _normalize_for_matching(query)
    query_terms = set(normalized_query.split())
    if len(query_terms - STOP_WORDS - NEGATION_TERMS) < MIN_QUERY_TERMS:
        return LookupResult("no_match")

    scored_entries = []
    for entry in entries:
        question = entry.get("canonical_question", "")
        normalized_question = _normalize_for_matching(question)
        if normalized_question:
            question_terms = set(normalized_question.split())
            # Partial scores can overlook a small but important negation word.
            if bool(query_terms & NEGATION_TERMS) != bool(question_terms & NEGATION_TERMS):
                continue

            # Use the better of order-insensitive and partial-text similarity.
            scored_entries.append((
                max(
                    fuzz.token_sort_ratio(normalized_query, normalized_question),
                    fuzz.partial_ratio(normalized_query, normalized_question),
                ),
                entry,
            ))

    # Keep one score ordering for both direct matching and AI candidate retrieval.
    scored_entries.sort(key=lambda scored_entry: scored_entry[0], reverse=True)
    if not scored_entries:
        return LookupResult("no_match")

    qualifying_entries = [
        (score, entry)
        for score, entry in scored_entries
        if score >= SIMILARITY_THRESHOLD
    ]
    # A single 95% match is strong enough to return without calling AI.
    if len(qualifying_entries) == 1:
        return LookupResult("matched", qualifying_entries[0][1])

    # Use the lower floor only to form a shortlist; it never approves an answer.
    shortlist = [
        scored_entry
        for scored_entry in scored_entries
        if scored_entry[0] >= RERANKER_CANDIDATE_THRESHOLD
    ][:MAX_RERANK_CANDIDATES]
    if not shortlist:
        return LookupResult("no_match")
    if reranker is None:
        # Without AI, do not guess among weaker candidates.
        return LookupResult("ambiguous" if len(shortlist) > 1 else "no_match")

    # Reranker context contains only question text, never answer metadata.
    candidates = [
        RerankCandidate(str(index), entry["canonical_question"])
        for index, (_, entry) in enumerate(shortlist, 1)
    ]
    selected_id = reranker.select_candidate(query, candidates)
    if selected_id is None:
        # The reranker explicitly deferred because the intent was unclear.
        return LookupResult("ambiguous")

    for candidate, (_, entry) in zip(candidates, shortlist):
        if candidate.candidate_id == selected_id:
            return LookupResult("matched", entry)

    raise ValueError("Reranker selected a candidate outside the shortlist.")
