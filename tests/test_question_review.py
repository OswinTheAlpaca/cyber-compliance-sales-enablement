import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from library.question_review import QuestionReviewQueue


# Use isolated temporary databases so tests never touch the live review queue.
class QuestionReviewQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "review.sqlite3"
        self.queue = QuestionReviewQueue(self.database_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_records_only_question_and_lookup_outcome(self):
        self.queue.record("Where is data stored?", "no_match")

        items = self.queue.pending_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].question, "Where is data stored?")
        self.assertEqual(items[0].outcome, "no_match")

        with closing(sqlite3.connect(self.database_path)) as connection:
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(question_review)")
            }
        self.assertNotIn("answer", columns)
        self.assertNotIn("control_status", columns)

    def test_groups_normalized_duplicates_and_counts_occurrences(self):
        self.queue.record("Where is customer data stored?", "no_match")
        self.queue.record(" WHERE is customer data stored! ", "no_match")

        items = self.queue.pending_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].occurrence_count, 2)
        self.assertEqual(items[0].question, "WHERE is customer data stored!")

    def test_keeps_ambiguous_and_unmatched_outcomes_separate(self):
        self.queue.record("Where is data stored?", "no_match")
        self.queue.record("Where is data stored?", "ambiguous")

        self.assertEqual(
            {item.outcome for item in self.queue.pending_items()},
            {"no_match", "ambiguous"},
        )

    def test_does_not_store_empty_or_punctuation_only_queries(self):
        self.queue.record("   ", "no_match")
        self.queue.record("?!", "ambiguous")

        self.assertEqual(self.queue.pending_items(), [])

    def test_rejects_outcomes_other_than_no_match_or_ambiguous(self):
        with self.assertRaises(ValueError):
            self.queue.record("Question", "matched")

    def test_resolved_items_are_hidden_and_reopened_if_seen_again(self):
        self.queue.record("Question to review", "no_match")
        item = self.queue.pending_items()[0]

        self.queue.resolve(item.item_id)
        self.assertEqual(self.queue.pending_items(), [])

        self.queue.record("Question to review", "no_match")
        reopened = self.queue.pending_items()
        self.assertEqual(len(reopened), 1)
        self.assertEqual(reopened[0].occurrence_count, 2)

    def test_resolved_records_expire_after_retention_period_but_pending_remain(self):
        self.queue.record("Resolved question", "no_match")
        self.queue.record("Pending question", "ambiguous")
        resolved_item = next(
            item for item in self.queue.pending_items()
            if item.question == "Resolved question"
        )
        self.queue.resolve(resolved_item.item_id)

        old_timestamp = (
            datetime.now(timezone.utc) - timedelta(days=91)
        ).isoformat()
        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "UPDATE question_review SET resolved_at = ? WHERE id = ?",
                    (old_timestamp, resolved_item.item_id),
                )

        self.queue.purge_expired_resolved()
        remaining = self.queue.pending_items()
        self.assertEqual([item.question for item in remaining], ["Pending question"])

    def test_resolve_rejects_unknown_item_id(self):
        with self.assertRaisesRegex(ValueError, "No pending review item"):
            self.queue.resolve(999)


if __name__ == "__main__":
    unittest.main()
