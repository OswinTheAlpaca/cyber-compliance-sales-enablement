import argparse
from pathlib import Path

from library.mock_drata_api import create_mock_drata_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local mock Drata controls API")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    base = Path(__file__).parent
    server = create_mock_drata_server(
        str(base / "data" / "mock_drata_controls.json"),
        args.port,
    )
    print(f"Mock Drata API listening at http://127.0.0.1:{args.port}/v1/controls")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping mock Drata API.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
