import json
from typing import Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from library.control_loader import load_controls, parse_control_payload

REQUEST_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 1_000_000
DEFAULT_CONTROL_API_URL = "http://127.0.0.1:8765/v1/controls"


# A control provider must return the same normalized mapping regardless of source.
class ControlSource(Protocol):
    def load_controls(self) -> dict[str, str]:
        ...


class JsonFileControlSource:
    def __init__(self, filepath: str):
        self._filepath = filepath

    def load_controls(self) -> dict[str, str]:
        return load_controls(self._filepath)


class HttpControlSource:
    def __init__(
        self,
        endpoint: str,
        timeout: int = REQUEST_TIMEOUT_SECONDS,
    ):
        parsed_endpoint = urlsplit(endpoint)
        if parsed_endpoint.scheme not in {"http", "https"} or not parsed_endpoint.netloc:
            raise ValueError("Control API URL must use HTTP or HTTPS.")
        if timeout <= 0:
            raise ValueError("Control API timeout must be greater than zero.")

        self._endpoint = endpoint
        self._timeout = timeout

    def load_controls(self) -> dict[str, str]:
        request = Request(self._endpoint, headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise RuntimeError(
                        f"Control API returned HTTP status {response.status}."
                    )
                if response.headers.get_content_type() != "application/json":
                    raise RuntimeError("Control API did not return JSON.")
                # Bound response reads so malformed endpoints cannot return unbounded data.
                payload_bytes = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            raise RuntimeError(
                f"Control API returned HTTP status {error.code}."
            ) from error
        except (URLError, TimeoutError) as error:
            raise RuntimeError("Unable to reach the control API.") from error

        if len(payload_bytes) > MAX_RESPONSE_BYTES:
            raise ValueError("Control API response exceeds the size limit.")

        try:
            payload = json.loads(payload_bytes)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError("Control API returned invalid JSON.") from error

        return parse_control_payload(payload)


def create_control_source(
    environment: Mapping[str, str],
    fallback_filepath: str,
) -> ControlSource:
    # Keep source selection outside the lookup and release-policy logic.
    source = environment.get("DRATA_CONTROLS_SOURCE", "api").strip().lower()
    if source == "file":
        return JsonFileControlSource(fallback_filepath)
    if source == "api":
        endpoint = environment.get(
            "DRATA_CONTROLS_URL",
            DEFAULT_CONTROL_API_URL,
        ).strip()
        if not endpoint:
            raise ValueError("DRATA_CONTROLS_URL is required for API control data.")
        return HttpControlSource(endpoint)
    raise ValueError(f"Unsupported control data source: {source}")
