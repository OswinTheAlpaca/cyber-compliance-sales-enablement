import os
import os
from pathlib import Path

from dotenv import load_dotenv

from library.ingestor import build_library
from library.control_loader import load_controls
from library.lookup import lookup_question
from library.release_policy import customer_answer, enrich_entries
from library.reranker_factory import create_question_reranker


# Prompt for questions and display only policy-approved answers.
def main() -> None:
    base = Path(__file__).parent
    # Load local credentials from the ignored .env file before selecting a provider.
    load_dotenv(base / ".env")
    reranker = create_question_reranker(os.environ)
    library = build_library([
        str(base / "data" / "questions_library.csv"),
        str(base / "data" / "caiq_sample.csv"),
    ])
    controls = load_controls(str(base / "data" / "mock_drata_controls.json"))
    customer_library = enrich_entries(library, controls)

    while True:
        query = input("Ask a security question (or type 'quit' to exit): ").strip()
        if query.lower() in {"quit", "exit"}:
            break

        result = lookup_question(query, customer_library, reranker)
        if result.status == "matched" and result.entry is not None:
            print(customer_answer(result.entry))
        elif result.status == "ambiguous":
            print("I found multiple close matches. Please rephrase your question.")
        else:
            print("No close match found. Please contact the Security team.")


if __name__ == "__main__":
    main()