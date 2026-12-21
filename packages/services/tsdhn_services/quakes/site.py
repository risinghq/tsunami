"""The site's service routes: quakes, forecasts and forecast jobs.

The site keeps each quake's summary and documents in D1 and its grids in R2.
The service authenticates with the token the site holds as COMPUTE_API_TOKEN.
"""

import gzip
from pathlib import Path
from typing import Any

import urllib3

from tsdhn.domain import EarthquakeInput

__all__ = ["Site", "SiteError"]


class SiteError(Exception):
    """The site refused a request."""


class Site:
    def __init__(self, http: urllib3.PoolManager, url: str, token: str) -> None:
        self._http = http
        self._url = url.rstrip("/")
        self._token = token

    def quakes(self) -> list[dict[str, Any]]:
        """Return every stored quake's summary, newest origin first."""
        answer = self._request("GET", "/api/quakes")
        quakes: list[dict[str, Any]] = answer.json()["quakes"]
        return quakes

    def put_quake(self, quake: dict[str, Any]) -> None:
        """Store a quake's summary and documents, replacing an earlier map."""
        self._request("PUT", f"/api/quakes/{quake['number']}", json=quake)

    def put_grid(self, number: int, path: Path) -> None:
        """Store one grid, gzipped; the site serves it with that encoding."""
        body = gzip.compress(path.read_bytes(), compresslevel=6)
        self._request(
            "PUT",
            f"/api/quakes/{number}/files/{path.name}",
            body=body,
            headers={"Content-Type": "application/octet-stream"},
        )

    def forecasts(self) -> list[dict[str, Any]]:
        """Return every forecast's summary, newest origin first."""
        answer = self._request("GET", "/api/forecasts")
        forecasts: list[dict[str, Any]] = answer.json()["forecasts"]
        return forecasts

    def put_forecast(self, forecast: dict[str, Any]) -> None:
        self._request("PUT", f"/api/forecasts/{forecast['event']}", json=forecast)

    def submit(self, simulation_id: str, data: EarthquakeInput) -> str:
        """Queue a forecast job, or find the one queued before; return its status."""
        body = {
            "simulation_id": simulation_id,
            "input": data.model_dump(mode="json"),
            "model": "forecast",
        }
        status: str = self._request("POST", "/api/jobs", json=body).json()["status"]
        return status

    def job(self, simulation_id: str) -> dict[str, Any]:
        job: dict[str, Any] = self._request("GET", f"/api/jobs/{simulation_id}").json()
        return job

    def outputs(self, simulation_id: str) -> dict[str, str]:
        """Return each output's name and stored file name."""
        answer = self._request("GET", f"/api/jobs/{simulation_id}/outputs").json()
        return {output["name"]: output["filename"] for output in answer["outputs"]}

    def _request(
        self, method: str, path: str, headers: dict[str, str] | None = None, **send: Any
    ) -> urllib3.BaseHTTPResponse:
        response = self._http.request(
            method,
            f"{self._url}{path}",
            headers={"Authorization": f"Bearer {self._token}", **(headers or {})},
            **send,
        )
        if response.status >= 500:
            raise urllib3.exceptions.HTTPError(
                f"the site answered {response.status} to {method} {path}"
            )
        if response.status >= 400:
            raise SiteError(
                f"the site answered {response.status} to {method} {path}: "
                f"{response.data.decode(errors='replace')}"
            )
        return response
