import json
import unittest
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

from library.control_source import (
    HttpControlSource,
    JsonFileControlSource,
    create_control_source,
)
from library.mock_drata_api import create_mock_drata_server
from library.release_policy import RESTRICTED_MESSAGE, customer_answer, enrich_entries


FIXTURE_PATH = Path(__file__).parent.parent / "data" / "mock_drata_controls.json"


# Exercise the local endpoint and HTTP client without external services.
class MockDrataApiTests(unittest.TestCase):
    def setUp(self):
        self.server = create_mock_drata_server(str(FIXTURE_PATH), port=0)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_api_serves_only_control_ids_and_statuses(self):
        with urlopen(f"{self.base_url}/v1/controls", timeout=2) as response:
            payload = json.load(response)

        self.assertEqual(response.status, 200)
        self.assertTrue(all(
            set(control) == {"id", "status"}
            for control in payload["controls"]
        ))

    def test_http_source_loads_statuses_for_release_policy(self):
        controls = HttpControlSource(
            f"{self.base_url}/v1/controls",
        ).load_controls()
        entry = {
            "answer": "Restricted sample answer",
            "source_sensitivity": "public",
            "drata_control_id": "CTL-006",
        }

        enriched = enrich_entries([entry], controls)

        self.assertEqual(controls["CTL-006"], "failing")
        self.assertEqual(customer_answer(enriched[0]), RESTRICTED_MESSAGE)

    def test_http_source_surfaces_endpoint_errors(self):
        source = HttpControlSource(f"{self.base_url}/wrong-path")

        with self.assertRaisesRegex(RuntimeError, "HTTP status 404"):
            source.load_controls()

    def test_mock_api_returns_404_for_unknown_paths(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(f"{self.base_url}/unknown", timeout=2)

        self.assertEqual(error.exception.code, 404)


class ControlSourceFactoryTests(unittest.TestCase):
    def test_defaults_to_the_mock_drata_api(self):
        source = create_control_source({}, str(FIXTURE_PATH))

        self.assertIsInstance(source, HttpControlSource)
        self.assertEqual(
            source._endpoint,
            "http://127.0.0.1:8765/v1/controls",
        )

    def test_file_source_remains_available_when_explicitly_selected(self):
        source = create_control_source({
            "DRATA_CONTROLS_SOURCE": "file",
        }, str(FIXTURE_PATH))

        self.assertIsInstance(source, JsonFileControlSource)
        self.assertEqual(source.load_controls()["CTL-001"], "passing")

    def test_selects_http_source_from_environment(self):
        source = create_control_source({
            "DRATA_CONTROLS_SOURCE": "api",
            "DRATA_CONTROLS_URL": "http://127.0.0.1:8765/v1/controls",
        }, str(FIXTURE_PATH))

        self.assertIsInstance(source, HttpControlSource)

    def test_rejects_unknown_sources(self):
        with self.assertRaisesRegex(ValueError, "Unsupported control data source"):
            create_control_source(
                {"DRATA_CONTROLS_SOURCE": "unknown"},
                str(FIXTURE_PATH),
            )

    def test_http_source_rejects_non_http_urls(self):
        with self.assertRaisesRegex(ValueError, "HTTP or HTTPS"):
            HttpControlSource("file:///private/controls.json")


if __name__ == "__main__":
    unittest.main()
