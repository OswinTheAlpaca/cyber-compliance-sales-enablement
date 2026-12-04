import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from library.gemini_reranker import GeminiQuestionReranker
from library.reranker import RerankCandidate


# Mock the SDK so response handling tests never call the external API.
class GeminiQuestionRerankerTests(unittest.TestCase):
    @patch("library.gemini_reranker.genai.Client")
    def test_sends_questions_only_and_uses_stateless_structured_output(self, client_factory):
        client = client_factory.return_value
        client.interactions.create.return_value = SimpleNamespace(
            output_text='{"candidate_id": "2"}',
        )
        reranker = GeminiQuestionReranker("test-key", "test-model")

        result = reranker.select_candidate("Do you encrypt data?", [
            RerankCandidate("1", "Do you encrypt data at rest?"),
            RerankCandidate("2", "Do you encrypt data in transit?"),
        ])

        self.assertEqual(result, "2")
        client_factory.assert_called_once_with(api_key="test-key")
        request = client.interactions.create.call_args.kwargs
        self.assertEqual(request["model"], "test-model")
        self.assertFalse(request["store"])
        prompt = json.loads(request["input"])
        self.assertEqual(prompt["user_question"], "Do you encrypt data?")
        self.assertEqual(prompt["candidates"][1]["id"], "2")
        self.assertEqual(set(prompt), {"instructions", "user_question", "candidates"})
        self.assertTrue(all(
            set(candidate) == {"id", "question"}
            for candidate in prompt["candidates"]
        ))

    @patch("library.gemini_reranker.genai.Client")
    def test_returns_no_selection_when_model_requests_clarification(self, client_factory):
        client_factory.return_value.interactions.create.return_value = SimpleNamespace(
            output_text='{"candidate_id": "clarify"}',
        )
        reranker = GeminiQuestionReranker("test-key", "test-model")

        result = reranker.select_candidate("Do you encrypt data?", [
            RerankCandidate("1", "Do you encrypt data at rest?"),
        ])

        self.assertIsNone(result)

    @patch("library.gemini_reranker.genai.Client")
    def test_rejects_ids_outside_the_shortlist(self, client_factory):
        client_factory.return_value.interactions.create.return_value = SimpleNamespace(
            output_text='{"candidate_id": "unlisted"}',
        )
        reranker = GeminiQuestionReranker("test-key", "test-model")

        with self.assertRaises(ValueError):
            reranker.select_candidate("Question", [
                RerankCandidate("1", "Stored question"),
            ])

    @patch("library.gemini_reranker.genai.Client")
    def test_rejects_malformed_model_output(self, client_factory):
        client_factory.return_value.interactions.create.return_value = SimpleNamespace(
            output_text="not json",
        )
        reranker = GeminiQuestionReranker("test-key", "test-model")

        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            reranker.select_candidate("Question", [
                RerankCandidate("1", "Stored question"),
            ])


if __name__ == "__main__":
    unittest.main()
