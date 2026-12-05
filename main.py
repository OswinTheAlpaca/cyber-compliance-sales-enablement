import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from library.ingestor import build_library
from library.control_source import create_control_source
from library.lookup import lookup_question
from library.question_review import QuestionReviewQueue
from library.release_policy import customer_answer, enrich_entries
from library.reranker_factory import create_question_reranker


# Prompt for questions and display only policy-approved answers.
def main() -> None:
    parser = argparse.ArgumentParser(description="Security questionnaire answer lookup")
    review_commands = parser.add_mutually_exclusive_group()
    review_commands.add_argument(
        "--review",
        action="store_true",
        help="List questions awaiting Security team review",
    )
    review_commands.add_argument(
        "--resolve",
        type=int,
        metavar="ID",
        help="Resolve a review item after updating the library or dismissing it",
    )
    args = parser.parse_args()

    base = Path(__file__).parent
    # Load local credentials from the ignored .env file before selecting a provider.
    load_dotenv(base / ".env")
    review_queue = QuestionReviewQueue(base / "data" / "question_review.sqlite3")

    if args.review:
        items = review_queue.pending_items()
        if not items:
            print("No questions are awaiting review.")
            return
        for item in items:
            print(
                f"ID {item.item_id} | {item.outcome} | "
                f"seen {item.occurrence_count} time(s) | "
                f"last seen {item.last_seen_at} | {item.question}"
            )
        print(
            "Add approved entries to data/questions_library.csv, then resolve "
            "items with: python main.py --resolve ID"
        )
        return

    if args.resolve is not None:
        review_queue.resolve(args.resolve)
        print(f"Resolved review item {args.resolve}.")
        return

    reranker = create_question_reranker(os.environ)
    library = build_library([
        str(base / "data" / "questions_library.csv"),
        str(base / "data" / "caiq_sample.csv"),
    ])
    control_source = create_control_source(
        os.environ,
        str(base / "data" / "mock_drata_controls.json"),
    )
    controls = control_source.load_controls()
    customer_library = enrich_entries(library, controls)

    while True:
        query = input("Ask a security question (or type 'quit' to exit): ").strip()
        if query.lower() in {"quit", "exit"}:
            break

        result = lookup_question(query, customer_library, reranker)
        if result.status == "matched" and result.entry is not None:
            print(customer_answer(result.entry))
        else:
            # Keep misses and ambiguity separate for Security team triage.
            review_queue.record(query, result.status)
        if result.status == "ambiguous":
            print("I found multiple close matches. Please rephrase your question.")
        elif result.status == "no_match":
            print("No close match found. Please contact the Security team.")


if __name__ == "__main__":
    main()