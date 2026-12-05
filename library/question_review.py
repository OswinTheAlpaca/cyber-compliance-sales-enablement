import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

from library.normalizer import normalize_text

# Pending questions stay until reviewed; resolved records expire after this period.
RESOLVED_RETENTION_DAYS = 90


# A queue record contains only what reviewers need to triage the lookup.
class ReviewItem(NamedTuple):
    item_id: int
    question: str
    outcome: str
    occurrence_count: int
    first_seen_at: str
    last_seen_at: str


class QuestionReviewQueue:
    def __init__(self, database_path: Path):
        self._database_path = database_path
        self._initialize()
        self.purge_expired_resolved()

    def _initialize(self) -> None:
        with closing(sqlite3.connect(self._database_path)) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS question_review (
                        id INTEGER PRIMARY KEY,
                        normalized_question TEXT NOT NULL,
                        question TEXT NOT NULL,
                        outcome TEXT NOT NULL
                            CHECK (outcome IN ('no_match', 'ambiguous')),
                        occurrence_count INTEGER NOT NULL DEFAULT 1,
                        first_seen_at TEXT NOT NULL,
                        last_seen_at TEXT NOT NULL,
                        review_state TEXT NOT NULL DEFAULT 'pending'
                            CHECK (review_state IN ('pending', 'resolved')),
                        resolved_at TEXT,
                        UNIQUE (normalized_question, outcome)
                    )
                """)

    def record(self, question: str, outcome: str) -> None:
        if outcome not in {"no_match", "ambiguous"}:
            raise ValueError(f"Unsupported review outcome: {outcome}")

        question = question.strip()
        normalized_question = normalize_text(question)
        if not normalized_question:
            return

        # Store only the input question and lookup outcome, never the answer or controls.
        now = datetime.now(timezone.utc).isoformat()
        with closing(sqlite3.connect(self._database_path)) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO question_review (
                        normalized_question,
                        question,
                        outcome,
                        first_seen_at,
                        last_seen_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (normalized_question, outcome) DO UPDATE SET
                        question = excluded.question,
                        occurrence_count = question_review.occurrence_count + 1,
                        last_seen_at = excluded.last_seen_at,
                        review_state = 'pending',
                        resolved_at = NULL
                    """,
                    (
                        normalized_question,
                        question,
                        outcome,
                        now,
                        now,
                    ),
                )

    def pending_items(self) -> list[ReviewItem]:
        with closing(sqlite3.connect(self._database_path)) as connection:
            # Prioritize questions repeated most often, then the most recently seen.
            rows = connection.execute(
                """
                SELECT id, question, outcome, occurrence_count, first_seen_at, last_seen_at
                FROM question_review
                WHERE review_state = 'pending'
                ORDER BY occurrence_count DESC, last_seen_at DESC
                """
            ).fetchall()
        return [ReviewItem(*row) for row in rows]

    def resolve(self, item_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with closing(sqlite3.connect(self._database_path)) as connection:
            with connection:
                cursor = connection.execute(
                    """
                    UPDATE question_review
                    SET review_state = 'resolved', resolved_at = ?
                    WHERE id = ? AND review_state = 'pending'
                    """,
                    (now, item_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError(f"No pending review item with ID {item_id}.")

    def purge_expired_resolved(self) -> None:
        # Retention applies only to resolved items, never to pending questions.
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=RESOLVED_RETENTION_DAYS)
        ).isoformat()
        with closing(sqlite3.connect(self._database_path)) as connection:
            with connection:
                connection.execute(
                    """
                    DELETE FROM question_review
                    WHERE review_state = 'resolved' AND resolved_at < ?
                    """,
                    (cutoff,),
                )
