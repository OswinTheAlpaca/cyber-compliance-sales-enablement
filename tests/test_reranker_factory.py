import unittest

from library.gemini_reranker import GeminiQuestionReranker
from library.reranker_factory import create_question_reranker


# Cover provider selection and required configuration without using real credentials.
class RerankerFactoryTests(unittest.TestCase):
    def test_none_provider_disables_ai_reranking(self):
        self.assertIsNone(create_question_reranker({"RERANKER_PROVIDER": "none"}))

    def test_gemini_requires_credentials_and_model(self):
        with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY and GEMINI_MODEL"):
            create_question_reranker({"RERANKER_PROVIDER": "gemini"})

    def test_creates_gemini_adapter_from_environment(self):
        reranker = create_question_reranker({
            "RERANKER_PROVIDER": "gemini",
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "test-model",
        })

        self.assertIsInstance(reranker, GeminiQuestionReranker)

    def test_rejects_unknown_provider(self):
        with self.assertRaisesRegex(ValueError, "Unsupported reranker provider"):
            create_question_reranker({"RERANKER_PROVIDER": "unknown"})


if __name__ == "__main__":
    unittest.main()
