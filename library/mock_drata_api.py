import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from library.control_loader import load_controls

CONTROLS_PATH = "/v1/controls"


def create_mock_drata_server(
    controls_filepath: str,
    port: int = 8765,
) -> ThreadingHTTPServer:
    # Bind to loopback only; this mock serves local sample data, not a public API.
    control_statuses = load_controls(controls_filepath)
    # Expose only fields the application needs, not owners or failure details.
    response_body = json.dumps({
        "controls": [
            {"id": control_id, "status": status}
            for control_id, status in control_statuses.items()
        ],
    }).encode("utf-8")

    class MockDrataHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != CONTROLS_PATH:
                self.send_error(404, "Not found")
                return

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)

    server = ThreadingHTTPServer(("127.0.0.1", port), MockDrataHandler)
    server.daemon_threads = True
    return server
