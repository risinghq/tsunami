"""The site's quake routes, as the quakes service calls them.

The site keeps each quake's summary and documents in D1 and its grids in R2.
The service authenticates with the compute token, which the site holds as
COMPUTE_API_TOKEN.
"""

import gzip
from pathlib import Path
from typing import Any

import urllib3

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
