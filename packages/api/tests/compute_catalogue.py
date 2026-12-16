"""The compute API's forecast routes and the site's quake routes, in memory.

The quakes service reaches these routes over HTTP. Tests serve them from here,
behind the real clients, so the service's requests and the stored rows are
both visible.
"""

import gzip
import json
from typing import Any

COMPUTE = "http://api:8000/api/v1"
SITE = "https://site.example"


class Answer:
    def __init__(self, status: int, document: Any = None) -> None:
        self.status = status
        self.data = b"" if document is None else json.dumps(document).encode()

    def json(self) -> Any:
        return json.loads(self.data)


class Catalogue:
    """`GET` and `PUT` on `/forecasts` and `/api/quakes`, keyed as the tables
    are. Grids land in `grids`, unzipped, keyed `{number}/{name}`."""

    def __init__(self) -> None:
        self.quakes: dict[str, dict[str, Any]] = {}
        self.forecasts: dict[str, dict[str, Any]] = {}
        self.grids: dict[str, bytes] = {}
        self.down = False

    def request(self, method: str, path: str, body: Any) -> Answer:
        if self.down:
            return Answer(503, {"detail": "down"})
        kind, *key = path.strip("/").removeprefix("api/").split("/")
        if key[1:2] == ["files"]:
            self.grids[f"{key[0]}/{key[2]}"] = gzip.decompress(body)
            return Answer(204)
        rows = self.quakes if kind == "quakes" else self.forecasts
        if method == "PUT":
            rows[key[0]] = body
            return Answer(204)
        return Answer(200, {kind: self.listed(kind)})

    def listed(self, kind: str) -> list[dict[str, Any]]:
        """Every row of `kind`, newest origin first, as `GET /{kind}` lists it."""
        rows = self.quakes if kind == "quakes" else self.forecasts
        return sorted(rows.values(), key=lambda row: row["origin"], reverse=True)

    def client_pool(self) -> CataloguePool:
        return CataloguePool(self)


class CataloguePool:
    """An HTTP pool that reaches only the catalogue."""

    def __init__(self, catalogue: Catalogue) -> None:
        self._catalogue = catalogue

    def request(
        self, method: str, url: str, json: Any = None, body: Any = None, **_: Any
    ) -> Answer:
        path = url.removeprefix(COMPUTE).removeprefix(SITE)
        return self._catalogue.request(method, path, json if body is None else body)
