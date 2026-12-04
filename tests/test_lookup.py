import unittest

from library.lookup import lookup_question
from library.release_policy import RESTRICTED_MESSAGE, customer_answer, enrich_entries
from library.reranker import RerankCandidate


# Return a selected ID deterministically so lookup behavior can be tested offline.
class FixedReranker:
    def __init__(self, selected_id):
        self.selected_id = selected_id
        self.query = None
        self.candidates = None

    def select_candidate(self, query, candidates):
        self.query = query
        self.candidates = candidates
        return self.selected_id


class QuestionLookupTests(unittest.TestCase):
    def setUp(self):
        self.entries = [
            {
                "canonical_question": "Do you encrypt data at rest?",
                "answer": "Data at rest is encrypted.",
                "source_sensitivity": "public",
                "drata_control_id": "CTL-001",
            },
            {
                "canonical_question": "Do you encrypt data in transit?",
                "answer": "Data in transit is encrypted.",
                "source_sensitivity": "public",
                "drata_control_id": "CTL-002",
            },
        ]

    def test_normalizes_case_and_punctuation_for_exact_question(self):
        result = lookup_question("  DO YOU ENCRYPT DATA AT REST!  ", self.entries)

        self.assertEqual(result.status, "matched")
        self.assertEqual(result.entry["answer"], "Data at rest is encrypted.")

    def test_accepts_a_close_wording_variation_above_the_threshold(self):
        result = lookup_question("Do you encrypt data at rests?", self.entries)

        self.assertEqual(result.status, "matched")
        self.assertEqual(result.entry["drata_control_id"], "CTL-001")

    def test_matches_known_abbreviation_to_its_expansion(self):
        entries = [{
            "canonical_question": "Do you have multi-factor authentication?",
            "answer": "MFA is mandatory.",
        }]

        result = lookup_question("Do you have MFA?", entries)

        self.assertEqual(result.status, "matched")
        self.assertEqual(result.entry["answer"], "MFA is mandatory.")

    def test_ignores_word_order_when_matching(self):
        result = lookup_question("At rest, do you encrypt data?", self.entries)

        self.assertEqual(result.status, "matched")
        self.assertEqual(result.entry["drata_control_id"], "CTL-001")

    def test_rejects_a_question_below_the_strict_threshold(self):
        result = lookup_question("What is your office location?", self.entries)

        self.assertEqual(result.status, "no_match")
        self.assertIsNone(result.entry)

    def test_does_not_match_a_negated_question(self):
        result = lookup_question("Do you not encrypt data at rest?", self.entries)

        self.assertEqual(result.status, "no_match")

    def test_partial_question_with_multiple_possible_answers_requests_clarification(self):
        result = lookup_question("Do you encrypt data?", self.entries)

        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.entry)

    def test_semantically_close_query_is_sent_to_reranker(self):
        reranker = FixedReranker("1")

        result = lookup_question("Do you encrypt stored data?", self.entries, reranker)

        self.assertEqual(result.status, "matched")
        self.assertEqual(result.entry["drata_control_id"], "CTL-001")
        self.assertEqual(
            reranker.candidates,
            [
                RerankCandidate("1", "Do you encrypt data at rest?"),
                RerankCandidate("2", "Do you encrypt data in transit?"),
            ],
        )

    def test_semantically_close_query_without_reranker_does_not_guess(self):
        result = lookup_question("Do you encrypt stored data?", self.entries)

        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.entry)

    def test_reranked_match_still_obeys_release_policy(self):
        entries = enrich_entries(self.entries, {
            "CTL-001": "failing",
            "CTL-002": "passing",
        })
        reranker = FixedReranker("1")

        result = lookup_question("Do you encrypt stored data?", entries, reranker)

        self.assertEqual(result.status, "matched")
        self.assertEqual(customer_answer(result.entry), RESTRICTED_MESSAGE)

    def test_reranker_selects_only_from_question_only_shortlist(self):
        reranker = FixedReranker("2")

        result = lookup_question("Do you encrypt data?", self.entries, reranker)

        self.assertEqual(result.status, "matched")
        self.assertEqual(result.entry["drata_control_id"], "CTL-002")
        self.assertEqual(reranker.query, "Do you encrypt data?")
        self.assertEqual(
            reranker.candidates,
            [
                RerankCandidate("1", "Do you encrypt data at rest?"),
                RerankCandidate("2", "Do you encrypt data in transit?"),
            ],
        )

    def test_reranker_can_defer_when_candidates_remain_ambiguous(self):
        reranker = FixedReranker(None)

        result = lookup_question("Do you encrypt data?", self.entries, reranker)

        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.entry)

    def test_invalid_reranker_selection_is_rejected(self):
        reranker = FixedReranker("not-a-candidate")

        with self.assertRaises(ValueError):
            lookup_question("Do you encrypt data?", self.entries, reranker)

    def test_question_with_too_few_meaningful_terms_does_not_match(self):
        result = lookup_question("Do you?", self.entries)

        self.assertEqual(result.status, "no_match")

    def test_requests_clarification_when_multiple_questions_pass_threshold(self):
        entries = [
            {"canonical_question": "Do you encrypt data at rest?"},
            {"canonical_question": "Do you encrypt data at rests?"},
        ]

        result = lookup_question("Do you encrypt data at rest?", entries)

        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.entry)

    def test_empty_or_punctuation_only_input_does_not_match(self):
        self.assertEqual(lookup_question("", self.entries).status, "no_match")
        self.assertEqual(lookup_question("?!", self.entries).status, "no_match")

    def test_matching_does_not_bypass_release_policy(self):
        entries = enrich_entries(self.entries, {
            "CTL-001": "failing",
            "CTL-002": "passing",
        })

        result = lookup_question("Do you encrypt data at rest?", entries)

        self.assertEqual(result.status, "matched")
        self.assertEqual(customer_answer(result.entry), RESTRICTED_MESSAGE)


if __name__ == "__main__":
    unittest.main()
