"""The compute API, as the quakes service calls it.

The quakes service has no database access. It reads and writes jobs, quake
maps and forecasts through these routes, with the same token the web server
uses.
"""

from typing import Any

import urllib3

from tsdhn.domain import EarthquakeInput

__all__ = ["Compute", "ComputeError"]


class ComputeError(Exception):
    """The compute API refused a request."""


class Compute:
    def __init__(self, http: urllib3.PoolManager, url: str, token: str) -> None:
        self._http = http
        self._url = url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def submit(self, simulation_id: str, data: EarthquakeInput) -> str:
        """Queue a forecast job, or find the one queued before; return its status."""
        body = {
            "simulation_id": simulation_id,
            "input": data.model_dump(mode="json"),
            "model": "forecast",
        }
        status: str = self._request("POST", "/jobs", body)["status"]
        return status

    def job(self, simulation_id: str) -> dict[str, Any]:
        return self._request("GET", f"/jobs/{simulation_id}")

    def outputs(self, simulation_id: str) -> dict[str, str]:
        """Return each output's name and stored file name."""
        answer = self._request("GET", f"/jobs/{simulation_id}/outputs")
        return {output["name"]: output["filename"] for output in answer["outputs"]}

    def quakes(self) -> list[dict[str, Any]]:
        """Return every mapped quake's summary, newest origin first."""
        quakes: list[dict[str, Any]] = self._request("GET", "/quakes")["quakes"]
        return quakes

    def put_quake(self, quake: dict[str, Any]) -> None:
        """Store a quake's summary and its small files."""
        self._request("PUT", f"/quakes/{quake['number']}", quake)

    def forecasts(self) -> list[dict[str, Any]]:
        """Return every forecast's summary, newest origin first."""
        forecasts: list[dict[str, Any]] = self._request("GET", "/forecasts")[
            "forecasts"
        ]
        return forecasts

    def put_forecast(self, forecast: dict[str, Any]) -> None:
        self._request("PUT", f"/forecasts/{forecast['event']}", forecast)

    def _request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        response = self._http.request(
            method, f"{self._url}{path}", json=body, headers=self._headers
        )
        if response.status >= 500:
            raise urllib3.exceptions.HTTPError(
                f"the compute API answered {response.status} to {method} {path}"
            )
        if response.status >= 400:
            raise ComputeError(
                f"the compute API answered {response.status} to {method} {path}: "
                f"{response.data.decode(errors='replace')}"
            )
        if response.status == 204:
            return {}
        answer: dict[str, Any] = response.json()
        return answer
